"""Commands: ``corpus-fetch <source> --dest <dir>`` and ``corpus-test <dir>``."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from corpus_datasets.common.corpus import CorpusNotFoundError, find_corpus_root
from corpus_datasets.common.verify import Report, verify_corpus
from corpus_datasets.fetch import FetchError, get_adapter

SPARK_NOTE = (
    "note: sql2iceberg's own corpus tests (converted SQL and generated PySpark on Spark) are NOT run: they can only "
    "read the corpus inside the sql2iceberg checkout. Pass --sql2iceberg <checkout> to run them (needs a sql2iceberg "
    "with SQL2ICEBERG_CORPUS_DIR support, see docs/requests-for-sql2iceberg.md). Everything above ran offline."
)
MAX_LINES = 40
ENV_VAR = "SQL2ICEBERG_CORPUS_DIR"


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
    args.dest = args.dest.resolve()  # a relative --dest broke the manifest's relative_to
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
    p.add_argument(
        "--sql2iceberg",
        type=Path,
        metavar="CHECKOUT",
        help=f"also run that sql2iceberg checkout's own corpus tests (pytest tests/corpus) against this corpus, via {ENV_VAR}; "
        "needs a sql2iceberg whose tests/corpus/tools/corpus_lib.py reads that variable",
    )
    return p


def _run_sql2iceberg_tests(checkout: Path, root: Path) -> int | None:
    """Run sql2iceberg's corpus tests on ``root``. Returns pytest's exit code, or None if they cannot run."""
    checkout, root = checkout.resolve(), root.resolve()  # the tests run inside the checkout, so paths must not be relative
    lib = checkout / "tests" / "corpus" / "tools" / "corpus_lib.py"
    if not lib.is_file() or ENV_VAR not in lib.read_text(encoding="utf-8"):
        print(
            f"error: {checkout} does not support {ENV_VAR} (tests/corpus/tools/corpus_lib.py); "
            "see docs/requests-for-sql2iceberg.md",
            file=sys.stderr,
        )
        return None
    env = dict(os.environ, **{ENV_VAR: str(root)})
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(checkout / "src"), env.get("PYTHONPATH")]))
    cmd = [sys.executable, "-m", "pytest", "tests/corpus", "-q", "-rs", "-p", "no:cacheprovider"]
    print(f"running sql2iceberg's corpus tests on {root}")
    done = subprocess.run(cmd, cwd=checkout, env=env, capture_output=True, text=True, check=False)  # noqa: S603
    lines = (done.stdout + done.stderr).strip().splitlines()
    print("\n".join(lines[-MAX_LINES:]))
    if " skipped" in lines[-1] if lines else False:
        print("note: the skipped tests above (for example Spark ones without pyspark, Java or the Iceberg jar) did not run.")
    return done.returncode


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
    if args.sql2iceberg is None:
        print(SPARK_NOTE)
        return 0 if report.ok else 1
    if not report.ok:
        print("sql2iceberg's tests were not run because verification failed.")
        return 1
    code = _run_sql2iceberg_tests(args.sql2iceberg, root)
    if code is None:
        return 2
    return 0 if code == 0 else 1
