"""Fixtures: a tiny valid corpus in several layouts, plus fakes for kagglehub and huggingface_hub."""

from __future__ import annotations

import json
import os
import shutil
import sys
import types
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from corpus_datasets.common.verify import table_content_checksum

HERE = Path(__file__).resolve().parent
REAL_CORPUS = HERE.parent.parent / "sql2iceberg-src" / "tests" / "corpus"
HF_SHA = "a" * 40

# (id, dialect, outcome, xfail_reason, oracle sql, expected.csv text)
CASES = [
    ("c_snow", "snowflake", "pass", None, "SELECT id, name FROM people ORDER BY id", "id,name\n1,ann\n2,bob\n"),
    ("c_pg", "postgres", "pass", None, "SELECT count(*) AS n FROM people", "n\n2\n"),
    ("c_ora", "oracle", "xfail", "converter gap: demo", "SELECT max(id) AS top FROM people", "top\n2\n"),
]


def write_case(domain_dir: Path, cid, dialect, outcome, reason, oracle_sql, expected):
    d = domain_dir / "cases" / cid
    d.mkdir(parents=True, exist_ok=True)
    meta = {
        "format_version": 1, "id": cid, "domain": domain_dir.name, "source_dialect": dialect,
        "complexity": "L2", "constructs": ["JOIN"], "order_sensitive": True, "float_tolerance": 0.0,
        "shared_parser": False, "expected_outcome": outcome,
    }
    if reason:
        meta["xfail_reason"] = reason
    (d / "case.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    (d / "source.sql").write_text("SELECT 1\n", encoding="utf-8")
    (d / "oracle.sql").write_text(oracle_sql + "\n", encoding="utf-8")
    (d / "expected.csv").write_text(expected, encoding="utf-8")


def make_corpus(root: Path, domain: str = "toy") -> Path:
    """<root>/<domain> with one table `people` and the three CASES; returns the corpus root."""
    d = root / domain
    (d / "data").mkdir(parents=True)
    table = pa.table({"id": pa.array([1, 2], pa.int64()), "name": ["ann", "bob"]})
    pq.write_table(table, d / "data" / "people.parquet")
    sums = {"seed": 1, "size": "ci", "tables": {"people": {
        "rows": 2, "sha256": table_content_checksum([tuple(r.values()) for r in table.to_pylist()])}}}
    (d / "data" / "checksums.json").write_text(json.dumps(sums), encoding="utf-8")
    schema = {"format_version": 1, "domain": domain, "seed": 1, "description": "toy",
              "tables": {"people": {"primary_key": ["id"], "foreign_keys": [],
                                    "columns": {"id": "bigint", "name": "varchar"}}}}
    (d / "schema.yaml").write_text(yaml.safe_dump(schema, sort_keys=False), encoding="utf-8")
    for case in CASES:
        write_case(d, *case)
    return root


@pytest.fixture()
def corpus(tmp_path) -> Path:
    return make_corpus(tmp_path / "corpus")


def layout(kind: str, base: Path) -> Path:
    """The same toy corpus in three download layouts; returns the folder an adapter would deliver."""
    inner = {"root": base, "repo": base / "tests" / "corpus", "nested": base / "pkg-1.0" / "data" / "corpus"}[kind]
    inner.mkdir(parents=True)
    make_corpus(inner)
    return base


@pytest.fixture(params=["root", "repo", "nested"])
def fixture_layout(request, tmp_path) -> Path:
    return layout(request.param, tmp_path / f"src_{request.param}")


# ---------------------------------------------------------------- fakes (no network, no credentials)
class AuthError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.response = types.SimpleNamespace(status_code=status)


@pytest.fixture()
def fake_kagglehub(monkeypatch, tmp_path, fixture_layout):
    calls = []
    mod = types.ModuleType("kagglehub")

    def dataset_download(handle, path=None, *, force_download=False, output_dir=None):
        calls.append(handle)
        if mod.fail:
            raise AuthError(mod.fail)
        version = handle.rsplit("/", 1)[1] if "/versions/" in handle else "7"
        owner, name = handle.split("/")[:2]
        out = tmp_path / "kh_cache" / "datasets" / owner / name / "versions" / version
        shutil.copytree(fixture_layout, out)
        return str(out)

    mod.fail = None
    mod.dataset_download = dataset_download
    mod.calls = calls
    monkeypatch.setitem(sys.modules, "kagglehub", mod)
    return mod


@pytest.fixture()
def fake_hub(monkeypatch, fixture_layout):
    seen = {"info": [], "download": []}
    mod = types.ModuleType("huggingface_hub")

    class HfApi:
        def dataset_info(self, repo_id, *, revision=None, token=None, **kw):
            seen["info"].append({"repo_id": repo_id, "revision": revision, "token": token})
            return types.SimpleNamespace(sha=mod.sha)

    def snapshot_download(repo_id, *, repo_type=None, revision=None, local_dir=None, token=None, **kw):
        seen["download"].append({"repo_id": repo_id, "repo_type": repo_type, "revision": revision, "token": token})
        if mod.fail:
            raise mod.fail
        shutil.copytree(fixture_layout, local_dir)
        return str(local_dir)

    mod.sha = HF_SHA
    mod.fail = None
    mod.HfApi = HfApi
    mod.snapshot_download = snapshot_download
    mod.seen = seen
    monkeypatch.setitem(sys.modules, "huggingface_hub", mod)
    return mod


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="live check: set RUN_LIVE=1 (anonymous, token-free, small public data)")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
