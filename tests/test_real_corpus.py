"""The local adapter end to end on the real sql2iceberg corpus (a read-only clone next to this repo)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
import yaml
from conftest import REAL_CORPUS

from corpus_datasets.cli import main_fetch, main_test
from corpus_datasets.common.verify import verify_corpus

CORPUS = Path(os.environ.get("CORPUS_DIR", REAL_CORPUS))
pytestmark = pytest.mark.skipif(not CORPUS.is_dir(), reason="real corpus not found; set CORPUS_DIR")


@pytest.fixture(scope="module")
def report():
    return verify_corpus(CORPUS)


def test_real_corpus_verifies_with_every_oracle_rerun(report):
    assert report.ok, "\n".join(map(str, report.errors))
    assert report.warnings == []
    assert report.oracle_checked == report.cases == 64


def test_real_corpus_dialects_and_xfail_reasons_are_all_handled(report):
    assert dict(report.by_dialect) == {"snowflake": 42, "postgres": 11, "oracle": 11}  # sql2iceberg 0.2.6
    assert dict(report.by_outcome) == {"pass": 51, "xfail": 13}
    assert len(report.xfail_reasons) == 13 and all(r.strip() for r in report.xfail_reasons.values())
    # the 12 PostgreSQL/Oracle xfail cases plus one Snowflake case
    names = {k.split("/")[-1] for k in report.xfail_reasons}
    assert {"pg_extract_dow_orders", "ora_add_months_month_end"} <= names


def test_fetch_local_then_test_on_the_real_corpus(tmp_path, capsys):
    dest = tmp_path / "dest"
    assert main_fetch([str(CORPUS), "--dest", str(dest)]) == 0
    m = json.loads((dest / "fetch.json").read_text())
    assert m["verified"] and m["errors"] == 0
    assert main_test([str(dest)]) == 0
    assert "64 cases" in capsys.readouterr().out


def test_a_damaged_copy_of_the_real_corpus_fails(tmp_path):
    copy = tmp_path / "corpus"
    shutil.copytree(CORPUS, copy)
    case = next((copy / "retail" / "cases").iterdir())
    (case / "expected.csv").write_text("x\n1\n", encoding="utf-8")
    sums = copy / "finance" / "data" / "checksums.json"
    d = json.loads(sums.read_text())
    d["tables"]["accounts"]["sha256"] = "0" * 64
    sums.write_text(json.dumps(d))
    r = verify_corpus(copy)
    texts = [str(f) for f in r.errors]
    assert not r.ok
    assert any("accounts.parquet" in t and "content checksum" in t for t in texts)
    assert any(case.name in t and "expected.csv" in t for t in texts)


def test_real_corpus_unsupported_format_version_fails(tmp_path):
    copy = tmp_path / "corpus"
    shutil.copytree(CORPUS, copy)
    p = copy / "logistics" / "schema.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["format_version"] = 2
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    assert any("unsupported format_version 2" in str(f) for f in verify_corpus(copy, run_oracle=False).errors)
