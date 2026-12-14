"""Commands: ``corpus-fetch <source> --dest <dir>`` and ``corpus-test <dir>``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from corpus_datasets.common.corpus import CorpusNotFoundError, find_corpus_root
from corpus_datasets.common.verify import Report, verify_corpus
from corpus_datasets.fetch import FetchError, get_adapter

SPARK_NOTE = (
    "note: sql2iceberg's own corpus tests (converted SQL and generated PySpark on Spark) are NOT run: they can only "
    "read the corpus inside the sql2iceberg checkout. See docs/requests-for-sql2iceberg.md for the one-line change "
    "that would allow it. Everything above ran offline."
)
MAX_LINES = 40


def _print_report(report: Report) -> None:
    print(f"corpus root: {report.root}")
    print(report.summary())
    shown = report.findings[:MAX_LINES]
    for f in shown:
        print(f"  {f}")
    if len(report.findings) > len(shown):
        print(f"  ... and {len(report.findings) - len(shown)} more")


def _fetch_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="corpus-fetch", description="Fetch a corpus and verify it before anything is run.")
    p.add_argument("source", help="local folder, hf:<owner>/<name> or kaggle:<owner>/<name>")
    p.add_argument("--dest", type=Path, required=True, help="new or empty folder")
    p.add_argument("--revision", help="pin: commit hash (hf), version number (kaggle) or manifest sha256 (local)")
    p.add_argument("--allow-unpinned", action="store_true", help="hf/kaggle: resolve the latest revision and record it")
    p.add_argument("--skip-oracle", action="store_true", help="skip the DuckDB re-run of every oracle.sql")
    return p


def main_fetch(argv: list[str] | None = None) -> int:
    args = _fetch_parser().parse_args(argv)
    try:
        adapter, name = get_adapter(args.source)
        result = adapter.fetch(name, args.dest, revision=args.revision, allow_unpinned=args.allow_unpinned)
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"fetched {result.source} at revision {result.revision} into {result.downloaded}")
    try:
        root = find_corpus_root(result.downloaded)
    except CorpusNotFoundError as exc:
        _write_manifest(args.dest, result, None, None)
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = verify_corpus(root, run_oracle=not args.skip_oracle)
    _write_manifest(args.dest, result, root, report)
    _print_report(report)
    if not report.ok:
        print("VERIFICATION FAILED: nothing was run. Do not use this corpus.", file=sys.stderr)
        return 1
    print("verification passed")
    return 0


def _write_manifest(dest: Path, result, root: Path | None, report: Report | None) -> None:
    manifest = {
        "source": result.source,
        "revision": result.revision,
        "corpus_root": None if root is None else root.relative_to(dest).as_posix(),
        "verified": bool(report and report.ok),
        "errors": None if report is None else len(report.errors),
        "warnings": None if report is None else len(report.warnings),
        "oracle_rerun": None if report is None else not report.oracle_skipped,
    }
    (dest / "fetch.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def _test_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="corpus-test", description="Verify a corpus folder (offline checks only).")
    p.add_argument("dir", type=Path, help="a corpus root, a sql2iceberg checkout, or a corpus-fetch --dest folder")
    p.add_argument("--skip-oracle", action="store_true")
    return p


def main_test(argv: list[str] | None = None) -> int:
    args = _test_parser().parse_args(argv)
    try:
        base = args.dir
        manifest = base / "fetch.json"
        if manifest.is_file():
            rel = json.loads(manifest.read_text(encoding="utf-8")).get("corpus_root")
            base = base / rel if rel else base
        root = find_corpus_root(base)
    except CorpusNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report = verify_corpus(root, run_oracle=not args.skip_oracle)
    _print_report(report)
    print(SPARK_NOTE)
    return 0 if report.ok else 1
