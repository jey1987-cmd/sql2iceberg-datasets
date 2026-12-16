"""Adapters with fixtures only: local folder, Kaggle (fake kagglehub) and Hugging Face (fake huggingface_hub)."""

from __future__ import annotations

import json

import pytest
from conftest import HF_SHA, AuthError

from corpus_datasets.cli import main_fetch, main_test
from corpus_datasets.common.corpus import find_corpus_root
from corpus_datasets.common.verify import verify_corpus
from corpus_datasets.fetch import get_adapter, parse_source


def run_fetch(source, dest, *extra):
    return main_fetch([source, "--dest", str(dest), *extra])


def manifest(dest):
    return json.loads((dest / "fetch.json").read_text())


# ---------------------------------------------------------------- source parsing
@pytest.mark.parametrize("source,expected", [
    ("hf:owner/name", ("hf", "owner/name")),
    ("kaggle:owner/name", ("kaggle", "owner/name")),
    ("C:\\corpus\\dir", ("local", "C:\\corpus\\dir")),
    ("/tmp/corpus", ("local", "/tmp/corpus")),
    ("relative/dir", ("local", "relative/dir")),
])
def test_parse_source(source, expected):
    assert parse_source(source) == expected


@pytest.mark.parametrize("source", ["hf:noslash", "hf:a/b/c", "kaggle:../x", "hf:"])
def test_bad_owner_name_is_refused(source, tmp_path, fake_hub, fake_kagglehub):
    assert run_fetch(source, tmp_path / "d", "--revision", HF_SHA) == 2


# ---------------------------------------------------------------- local
def test_local_adapter_in_every_layout_end_to_end(fixture_layout, tmp_path, capsys):
    dest = tmp_path / "dest"
    assert run_fetch(str(fixture_layout), dest) == 0
    m = manifest(dest)
    assert m["verified"] and m["errors"] == 0 and m["oracle_rerun"] is True
    assert len(m["revision"]) == 64
    out = capsys.readouterr().out
    assert "3 cases" in out and "1 snowflake" in out and "verification passed" in out
    assert main_test([str(dest)]) == 0  # corpus-test accepts a fetch --dest folder


def test_local_pin_must_match_the_content(corpus, tmp_path):
    first = tmp_path / "a"
    assert run_fetch(str(corpus), first) == 0
    revision = manifest(first)["revision"]
    assert run_fetch(str(corpus), tmp_path / "b", "--revision", revision) == 0
    assert run_fetch(str(corpus), tmp_path / "c", "--revision", "0" * 64) == 2


def test_local_missing_folder_and_nonempty_dest(corpus, tmp_path, capsys):
    assert run_fetch(str(tmp_path / "nope"), tmp_path / "d") == 2
    dest = tmp_path / "full"
    dest.mkdir()
    (dest / "x").write_text("x")
    assert run_fetch(str(corpus), dest) == 2
    assert "not empty" in capsys.readouterr().err


def test_fetch_of_a_damaged_corpus_fails_and_says_nothing_was_run(corpus, tmp_path, capsys):
    (corpus / "toy" / "cases" / "c_pg" / "oracle.sql").unlink()
    assert run_fetch(str(corpus), tmp_path / "d") == 1
    cap = capsys.readouterr()
    assert "missing file" in cap.out and "nothing was run" in cap.err
    assert manifest(tmp_path / "d")["verified"] is False


def test_fetch_of_something_that_is_not_a_corpus(tmp_path, capsys):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "readme.txt").write_text("hi")
    assert run_fetch(str(tmp_path / "src"), tmp_path / "d") == 1
    assert "no corpus found" in capsys.readouterr().err


# ---------------------------------------------------------------- Kaggle (fake kagglehub)
def test_kaggle_pinned_version(fake_kagglehub, tmp_path):
    assert run_fetch("kaggle:owner/data", tmp_path / "d", "--revision", "3") == 0
    assert fake_kagglehub.calls == ["owner/data/versions/3"]
    assert manifest(tmp_path / "d")["revision"] == "3" and manifest(tmp_path / "d")["source"] == "kaggle:owner/data"


def test_kaggle_unpinned_is_refused_unless_allowed(fake_kagglehub, tmp_path, capsys):
    assert run_fetch("kaggle:owner/data", tmp_path / "d") == 2
    assert "not pinned" in capsys.readouterr().err and fake_kagglehub.calls == []
    assert run_fetch("kaggle:owner/data", tmp_path / "e", "--allow-unpinned") == 0
    assert manifest(tmp_path / "e")["revision"] == "7"  # version read back from the path kagglehub returned


def test_kaggle_revision_must_be_a_number(fake_kagglehub, tmp_path):
    assert run_fetch("kaggle:owner/data", tmp_path / "d", "--revision", "abc") == 2


@pytest.mark.parametrize("status", [401, 403])
def test_kaggle_needing_a_login_stops_without_asking_for_credentials(fake_kagglehub, tmp_path, capsys, status):
    fake_kagglehub.fail = status
    assert run_fetch("kaggle:owner/data", tmp_path / "d", "--revision", "1") == 2
    err = capsys.readouterr().err
    assert "never asks for or reads credentials" in err and "local adapter" in err


def test_kaggle_not_found(fake_kagglehub, tmp_path, capsys):
    fake_kagglehub.fail = 404
    assert run_fetch("kaggle:owner/data", tmp_path / "d", "--revision", "1") == 2
    assert "no public dataset" in capsys.readouterr().err


def test_kaggle_adapter_without_kagglehub(monkeypatch, tmp_path, capsys):
    import sys

    monkeypatch.setitem(sys.modules, "kagglehub", None)  # makes `import kagglehub` raise ImportError
    assert run_fetch("kaggle:owner/data", tmp_path / "d", "--revision", "1") == 2
    assert "pip install" in capsys.readouterr().err


# ---------------------------------------------------------------- Hugging Face (fake huggingface_hub)
def test_hf_pinned_commit_is_anonymous_and_recorded(fake_hub, tmp_path):
    assert run_fetch("hf:owner/data", tmp_path / "d", "--revision", HF_SHA) == 0
    assert manifest(tmp_path / "d")["revision"] == HF_SHA
    (dl,) = fake_hub.seen["download"]
    assert dl == {"repo_id": "owner/data", "repo_type": "dataset", "revision": HF_SHA, "token": False}
    assert all(c["token"] is False for c in fake_hub.seen["info"])  # never a token, never the cached login


@pytest.mark.parametrize("revision", [None, "main", "abc123", HF_SHA[:39]])
def test_hf_unpinned_is_refused(fake_hub, tmp_path, capsys, revision):
    extra = [] if revision is None else ["--revision", revision]
    assert run_fetch("hf:owner/data", tmp_path / "d", *extra) == 2
    assert "not pinned" in capsys.readouterr().err
    assert fake_hub.seen == {"info": [], "download": []}  # refused before any network call


def test_hf_allow_unpinned_resolves_and_records_the_commit(fake_hub, tmp_path):
    assert run_fetch("hf:owner/data", tmp_path / "d", "--allow-unpinned") == 0
    assert fake_hub.seen["info"][0]["revision"] == "main" and fake_hub.seen["download"][0]["revision"] == HF_SHA
    assert manifest(tmp_path / "d")["revision"] == HF_SHA


def test_hf_hub_resolving_a_different_commit_is_refused(fake_hub, tmp_path, capsys):
    fake_hub.sha = "b" * 40
    assert run_fetch("hf:owner/data", tmp_path / "d", "--revision", HF_SHA) == 2
    assert "resolved" in capsys.readouterr().err and fake_hub.seen["download"] == []


def test_hf_gated_or_private_stops_without_a_token(fake_hub, tmp_path, capsys):
    class GatedRepoError(Exception):
        pass

    fake_hub.fail = GatedRepoError("401")
    assert run_fetch("hf:owner/data", tmp_path / "d", "--revision", HF_SHA) == 2
    assert "never uses a token" in capsys.readouterr().err


def test_hf_adapter_without_the_library(monkeypatch, tmp_path, capsys):
    import sys

    monkeypatch.setitem(sys.modules, "huggingface_hub", None)
    assert run_fetch("hf:owner/data", tmp_path / "d", "--revision", HF_SHA) == 2
    assert "pip install" in capsys.readouterr().err


# ---------------------------------------------------------------- interface
def test_every_adapter_has_the_same_small_interface():
    for source in ("some/dir", "hf:o/n", "kaggle:o/n"):
        adapter, _ = get_adapter(source)
        assert callable(adapter.fetch) and adapter.scheme in ("local", "hf", "kaggle")


def test_corpus_test_on_a_plain_corpus_folder_prints_the_spark_note(corpus, capsys):
    assert main_test([str(corpus)]) == 0
    assert "NOT run" in capsys.readouterr().out
    assert verify_corpus(find_corpus_root(corpus)).ok


def test_auth_error_helper_is_what_the_fakes_raise():
    assert AuthError(401).response.status_code == 401


# ---------------------------------------------------------------- --sql2iceberg
def _fake_checkout(tmp_path, *, supports_env, test_body="assert True"):
    """A stand-in for a sql2iceberg checkout: only the files corpus-test looks at plus one pytest file."""
    tools = tmp_path / "co" / "tests" / "corpus" / "tools"
    tools.mkdir(parents=True)
    (tools / "corpus_lib.py").write_text('import os\nX = os.environ.get("SQL2ICEBERG_CORPUS_DIR")\n' if supports_env else "X = 1\n")
    (tmp_path / "co" / "tests" / "corpus" / "test_fake.py").write_text(f"import os\n\ndef test_it():\n    {test_body}\n")
    return tmp_path / "co"


def test_corpus_test_runs_the_checkouts_tests_on_the_corpus(corpus, tmp_path, capsys):
    body = "assert os.environ['SQL2ICEBERG_CORPUS_DIR'].replace('\\\\', '/').endswith('/corpus')"
    co = _fake_checkout(tmp_path, supports_env=True, test_body=body)
    assert main_test([str(corpus), "--sql2iceberg", str(co)]) == 0
    out = capsys.readouterr().out
    assert "1 passed" in out and "NOT run" not in out


def test_corpus_test_reports_a_failing_checkout_test(corpus, tmp_path, capsys):
    co = _fake_checkout(tmp_path, supports_env=True, test_body="assert False")
    assert main_test([str(corpus), "--sql2iceberg", str(co)]) == 1
    assert "1 failed" in capsys.readouterr().out


def test_corpus_test_refuses_a_checkout_without_the_env_variable(corpus, tmp_path, capsys):
    co = _fake_checkout(tmp_path, supports_env=False)
    assert main_test([str(corpus), "--sql2iceberg", str(co)]) == 2
    assert "SQL2ICEBERG_CORPUS_DIR" in capsys.readouterr().err


def test_fetch_and_test_work_with_relative_paths(corpus, tmp_path, monkeypatch, capsys):
    co = _fake_checkout(tmp_path, supports_env=True)
    monkeypatch.chdir(tmp_path)
    assert main_fetch([str(corpus), "--dest", "out", "--allow-unpinned"]) == 0
    assert (tmp_path / "out" / "fetch.json").is_file()
    assert main_test(["out", "--sql2iceberg", "co"]) == 0
    assert "1 passed" in capsys.readouterr().out and co.is_dir()
