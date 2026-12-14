"""Verification: a good corpus passes; each kind of damage fails with a message that names the problem."""

from __future__ import annotations

import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from corpus_datasets.common.corpus import CorpusNotFoundError, find_corpus_root
from corpus_datasets.common.verify import verify_corpus


def messages(report):
    return [str(f) for f in report.errors]


def test_good_corpus_passes_and_counts_every_dialect_and_outcome(corpus):
    r = verify_corpus(corpus)
    assert r.ok and r.warnings == []
    assert (r.domains, r.tables, r.cases, r.oracle_checked) == (1, 1, 3, 3)
    assert dict(r.by_dialect) == {"snowflake": 1, "postgres": 1, "oracle": 1}
    assert dict(r.by_outcome) == {"pass": 2, "xfail": 1}
    assert list(r.xfail_reasons.values()) == ["converter gap: demo"]


def test_corrupted_checksum_fails(corpus):
    p = corpus / "toy" / "data" / "checksums.json"
    d = json.loads(p.read_text())
    d["tables"]["people"]["sha256"] = "0" * 64
    p.write_text(json.dumps(d))
    assert any("people.parquet" in m and "content checksum" in m for m in messages(verify_corpus(corpus)))


def test_changed_data_fails_and_oracle_is_not_run_on_it(corpus):
    pq.write_table(pa.table({"id": pa.array([1, 2], pa.int64()), "name": ["ann", "EVE"]}), corpus / "toy" / "data" / "people.parquet")
    r = verify_corpus(corpus)
    assert not r.ok and r.oracle_checked == 0
    assert any("content checksum" in m for m in messages(r))
    assert any("oracle re-run skipped" in m for m in messages(r))


def test_row_count_and_column_mismatch_fail(corpus):
    p = corpus / "toy" / "data" / "checksums.json"
    d = json.loads(p.read_text())
    d["tables"]["people"]["rows"] = 9
    p.write_text(json.dumps(d))
    pq.write_table(pa.table({"id": pa.array([1, 2], pa.int64()), "label": ["ann", "bob"]}), corpus / "toy" / "data" / "people.parquet")
    msgs = " | ".join(messages(verify_corpus(corpus, run_oracle=False)))
    assert "differ from schema.yaml" in msgs and "checksums.json says 9" in msgs


@pytest.mark.parametrize("which", ["schema.yaml", "cases/c_pg/case.yaml"])
def test_unsupported_format_version_fails(corpus, which):
    p = corpus / "toy" / which
    d = yaml.safe_load(p.read_text())
    d["format_version"] = 2
    p.write_text(yaml.safe_dump(d))
    assert any("unsupported format_version 2" in m for m in messages(verify_corpus(corpus, run_oracle=False)))


@pytest.mark.parametrize("name", ["case.yaml", "source.sql", "oracle.sql", "expected.csv"])
def test_missing_case_file_fails_and_names_the_file(corpus, name):
    (corpus / "toy" / "cases" / "c_ora" / name).unlink()
    assert any(f"c_ora{__import__('os').sep}{name}" in m and "missing file" in m for m in messages(verify_corpus(corpus)))


@pytest.mark.parametrize("rel", ["data/people.parquet", "data/checksums.json", "schema.yaml"])
def test_missing_data_file_fails(corpus, rel):
    (corpus / "toy" / rel).unlink()
    r = verify_corpus(corpus)
    assert not r.ok and any("missing file" in m for m in messages(r))


def test_a_domain_without_schema_yaml_is_not_silently_dropped(corpus):
    from conftest import make_corpus

    make_corpus(corpus, "second")
    (corpus / "second" / "schema.yaml").unlink()
    r = verify_corpus(corpus)
    assert r.domains == 1 and any("schema.yaml" in m and "missing file" in m for m in messages(r))


def test_expected_csv_differing_from_the_oracle_fails(corpus):
    (corpus / "toy" / "cases" / "c_snow" / "expected.csv").write_text("id,name\n1,ann\n2,CHANGED\n")
    assert any("differs from a fresh run of oracle.sql" in m and "c_snow" in m for m in messages(verify_corpus(corpus)))


def test_oracle_sql_that_fails_is_reported(corpus):
    (corpus / "toy" / "cases" / "c_pg" / "oracle.sql").write_text("SELECT * FROM nope\n")
    assert any("oracle.sql could not be compared" in m for m in messages(verify_corpus(corpus)))


def test_xfail_without_reason_and_pass_with_reason_fail(corpus):
    for cid, patch in (("c_ora", {"xfail_reason": ""}), ("c_snow", {"xfail_reason": "oops"})):
        p = corpus / "toy" / "cases" / cid / "case.yaml"
        d = yaml.safe_load(p.read_text())
        d.update(patch)
        p.write_text(yaml.safe_dump(d))
    msgs = " | ".join(messages(verify_corpus(corpus, run_oracle=False)))
    assert "xfail_reason is missing or empty" in msgs and "set on a case whose expected_outcome is pass" in msgs


def test_inconsistent_case_identity_fails(corpus):
    p = corpus / "toy" / "cases" / "c_pg" / "case.yaml"
    d = yaml.safe_load(p.read_text())
    d.update({"id": "other", "domain": "elsewhere"})
    p.write_text(yaml.safe_dump(d))
    msgs = " | ".join(messages(verify_corpus(corpus, run_oracle=False)))
    assert "differs from the folder name" in msgs and "differs from the domain folder" in msgs


def test_a_new_dialect_is_accepted_with_a_warning(corpus):
    p = corpus / "toy" / "cases" / "c_pg" / "case.yaml"
    d = yaml.safe_load(p.read_text())
    d["source_dialect"] = "mysql"
    p.write_text(yaml.safe_dump(d))
    r = verify_corpus(corpus)
    assert r.ok and any("unknown source_dialect 'mysql'" in str(w) for w in r.warnings)
    assert r.by_dialect["mysql"] == 1


def test_empty_expected_csv_is_an_error_not_a_crash(corpus):
    (corpus / "toy" / "cases" / "c_pg" / "expected.csv").write_text("")
    assert any("c_pg" in m and "empty" in m for m in messages(verify_corpus(corpus)))


def test_skip_oracle_still_checks_data_and_files(corpus):
    r = verify_corpus(corpus, run_oracle=False)
    assert r.ok and r.oracle_skipped and r.oracle_checked == 0
    assert "oracle re-run: skipped" in r.summary()


@pytest.mark.parametrize("kind", ["root", "repo", "nested"])
def test_find_corpus_root_in_each_layout(tmp_path, kind):
    from conftest import layout

    base = layout(kind, tmp_path / "dl")
    assert (find_corpus_root(base) / "toy" / "schema.yaml").is_file()


def test_no_corpus_and_ambiguous_corpus_are_errors(tmp_path):
    from conftest import make_corpus

    (tmp_path / "empty").mkdir()
    with pytest.raises(CorpusNotFoundError, match="no corpus found"):
        find_corpus_root(tmp_path / "empty")
    make_corpus(tmp_path / "two" / "a")
    make_corpus(tmp_path / "two" / "b")
    with pytest.raises(CorpusNotFoundError, match="more than one"):
        find_corpus_root(tmp_path / "two")
