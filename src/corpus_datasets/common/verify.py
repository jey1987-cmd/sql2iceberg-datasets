"""Verify a corpus after download. Nothing from the corpus is executed except oracle.sql in DuckDB.

Checks (format_version 1):
  * schema.yaml and every case.yaml carry a supported format_version
  * data/checksums.json covers exactly the tables of schema.yaml; each Parquet file exists, has the same
    columns as schema.yaml, the recorded row count and the recorded row-content checksum
  * every case folder has case.yaml, source.sql, oracle.sql and expected.csv, and case.yaml is consistent
    (id = folder name, domain = domain folder, expected_outcome pass or xfail, xfail has a reason)
  * expected.csv equals a fresh DuckDB run of oracle.sql (unless skipped)

Source dialects are not restricted: snowflake, postgres and oracle are the known ones (sql2iceberg 0.2.6);
any other dialect is accepted with a warning, so a new dialect never fails verification by itself.
"""

from __future__ import annotations

import collections
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.parquet as pq
import yaml

from corpus_datasets.common import oracle
from corpus_datasets.common.corpus import (
    CASE_FILES,
    SUPPORTED_FORMAT_VERSIONS,
    domain_dirs,
)

KNOWN_DIALECTS = frozenset({"snowflake", "postgres", "oracle"})
OUTCOMES = frozenset({"pass", "xfail"})
COMPLEXITIES = frozenset({"L2", "L3"})


@dataclass(frozen=True)
class Finding:
    level: str  # "error" or "warning"
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level}: {self.where}: {self.message}"


@dataclass
class Report:
    root: Path
    findings: list[Finding] = field(default_factory=list)
    domains: int = 0
    tables: int = 0
    cases: int = 0
    by_dialect: collections.Counter = field(default_factory=collections.Counter)
    by_outcome: collections.Counter = field(default_factory=collections.Counter)
    xfail_reasons: dict[str, str] = field(default_factory=dict)  # "domain/case" -> reason
    oracle_checked: int = 0
    oracle_skipped: bool = False

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def error(self, where, message):
        self.findings.append(Finding("error", str(where), message))

    def warn(self, where, message):
        self.findings.append(Finding("warning", str(where), message))

    def summary(self) -> str:
        dialects = ", ".join(f"{n} {d}" for d, n in sorted(self.by_dialect.items())) or "none"
        outcomes = ", ".join(f"{n} {o}" for o, n in sorted(self.by_outcome.items())) or "none"
        oracle_line = (
            "oracle re-run: skipped"
            if self.oracle_skipped
            else f"oracle re-run: {self.oracle_checked} of {self.cases} expected.csv compared"
        )
        return (
            f"{self.domains} domains, {self.tables} tables, {self.cases} cases\n"
            f"  source dialects: {dialects}\n"
            f"  expected outcomes: {outcomes}\n"
            f"  {oracle_line}\n"
            f"  {len(self.errors)} errors, {len(self.warnings)} warnings"
        )


def table_content_checksum(rows: list[tuple]) -> str:
    """Hash of the row values. Same algorithm as sql2iceberg ``table_checksum`` in
    tests/corpus/tools/corpus_lib.py (read, not imported); this is what checksums.json stores."""
    h = hashlib.sha256()
    for r in rows:
        h.update(
            json.dumps(
                [None if v is None else (v if isinstance(v, (bool, int)) else str(v)) for v in r],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        h.update(b"\n")
    return h.hexdigest()


def _load_yaml(path: Path, report: Report) -> dict | None:
    if not path.is_file():
        report.error(path, "missing file")
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        report.error(path, f"cannot parse: {exc}")
        return None
    if not isinstance(data, dict):
        report.error(path, "not a mapping")
        return None
    return data


def _format_ok(data: dict, path: Path, report: Report) -> bool:
    fv = data.get("format_version")
    if fv not in SUPPORTED_FORMAT_VERSIONS:
        report.error(path, f"unsupported format_version {fv!r}; supported: {sorted(SUPPORTED_FORMAT_VERSIONS)}")
        return False
    return True


def _verify_data(ddir: Path, report: Report) -> None:
    schema_path = ddir / "schema.yaml"
    schema = _load_yaml(schema_path, report)
    if schema is None or not _format_ok(schema, schema_path, report):
        return
    sums_path = ddir / "data" / "checksums.json"
    if not sums_path.is_file():
        report.error(sums_path, "missing file")
        return
    try:
        sums = json.loads(sums_path.read_text(encoding="utf-8"))["tables"]
    except (ValueError, KeyError) as exc:
        report.error(sums_path, f"cannot read: {exc!r}")
        return
    tables = schema.get("tables") or {}
    for extra in sorted(set(sums) - set(tables)):
        report.error(sums_path, f"checksum entry for {extra!r}, which is not a table of schema.yaml")
    for name, spec in tables.items():
        report.tables += 1
        pq_path = ddir / "data" / f"{name}.parquet"
        if name not in sums:
            report.error(sums_path, f"no checksum entry for table {name!r}")
            continue
        if not pq_path.is_file():
            report.error(pq_path, "missing file")
            continue
        try:
            table = pq.read_table(pq_path)
        except Exception as exc:  # noqa: BLE001  pyarrow raises several types for a damaged file
            report.error(pq_path, f"cannot read Parquet: {exc}")
            continue
        want_cols = list((spec.get("columns") or {}).keys())
        if table.column_names != want_cols:
            report.error(pq_path, f"columns {table.column_names} differ from schema.yaml {want_cols}")
        if table.num_rows != sums[name]["rows"]:
            report.error(pq_path, f"{table.num_rows} rows, checksums.json says {sums[name]['rows']}")
        try:
            actual = table_content_checksum([tuple(r.values()) for r in table.to_pylist()])
        except Exception as exc:  # noqa: BLE001  e.g. pyarrow needs tzdata on Windows for time-zone columns
            report.error(pq_path, f"cannot read the values: {type(exc).__name__}: {exc}")
            continue
        if actual != sums[name]["sha256"]:
            report.error(pq_path, f"content checksum {actual} differs from checksums.json {sums[name]['sha256']}")


def _verify_case(ddir: Path, case_dir: Path, report: Report, run_oracle: bool) -> None:
    where = f"{ddir.name}/cases/{case_dir.name}"
    report.cases += 1
    missing = [f for f in CASE_FILES if not (case_dir / f).is_file()]
    for f in missing:
        report.error(case_dir / f, "missing file (every case folder needs " + ", ".join(CASE_FILES) + ")")
    case = None if "case.yaml" in missing else _load_yaml(case_dir / "case.yaml", report)
    if case is None or not _format_ok(case, case_dir / "case.yaml", report):
        return
    if case.get("id") != case_dir.name:
        report.error(where, f"case.yaml id {case.get('id')!r} differs from the folder name")
    if case.get("domain") != ddir.name:
        report.error(where, f"case.yaml domain {case.get('domain')!r} differs from the domain folder")
    dialect = case.get("source_dialect")
    if not isinstance(dialect, str) or not dialect:
        report.error(where, "source_dialect is missing")
    else:
        report.by_dialect[dialect] += 1
        if dialect not in KNOWN_DIALECTS:
            report.warn(where, f"unknown source_dialect {dialect!r} (known: {sorted(KNOWN_DIALECTS)}); accepted")
    if case.get("complexity") not in COMPLEXITIES:
        report.warn(where, f"complexity {case.get('complexity')!r} is not one of {sorted(COMPLEXITIES)}")
    outcome = case.get("expected_outcome")
    if outcome not in OUTCOMES:
        report.error(where, f"expected_outcome {outcome!r} must be one of {sorted(OUTCOMES)}")
    else:
        report.by_outcome[outcome] += 1
        reason = case.get("xfail_reason")
        if outcome == "xfail":
            if not (isinstance(reason, str) and reason.strip()):
                report.error(where, "expected_outcome is xfail but xfail_reason is missing or empty")
            else:
                report.xfail_reasons[where] = reason
        elif reason:
            report.error(where, "xfail_reason is set on a case whose expected_outcome is pass")
    if not case.get("constructs"):
        report.warn(where, "constructs is empty")
    if not run_oracle or missing:
        return
    try:
        con = oracle.connect_seed(ddir)  # fresh database per case, as sql2iceberg's own oracle runner does
        cols, rows = oracle.run_oracle(con, (case_dir / "oracle.sql").read_text(encoding="utf-8"))
        exp_cols, exp_rows = oracle.read_expected(case_dir / "expected.csv")
    except Exception as exc:  # noqa: BLE001  DuckDB and csv raise many types; each becomes a finding
        report.error(where, f"oracle.sql could not be compared: {type(exc).__name__}: {exc}")
        return
    report.oracle_checked += 1
    diffs = oracle.compare(
        cols,
        rows,
        exp_cols,
        exp_rows,
        order_sensitive=bool(case.get("order_sensitive", False)),
        tol=float(case.get("float_tolerance", 0.0) or 0.0),
    )
    for d in diffs:
        report.error(where, f"expected.csv differs from a fresh run of oracle.sql: {d}")


def verify_corpus(root: Path, *, run_oracle: bool = True) -> Report:
    """Verify every domain under ``root``. Never raises for a bad corpus; see ``Report.ok``."""
    report = Report(root=root, oracle_skipped=not run_oracle)
    if run_oracle:
        try:
            import duckdb  # noqa: F401
        except ImportError:
            report.error(root, "duckdb is not installed (pip install 'corpus-datasets[oracle]') or pass --skip-oracle")
            run_oracle = False
            report.oracle_skipped = True
    for orphan in sorted(p for p in root.iterdir() if p.is_dir() and not (p / "schema.yaml").is_file()
                         and ((p / "data").is_dir() or (p / "cases").is_dir())):
        report.error(orphan / "schema.yaml", "missing file (the folder has data or cases, so it is a domain)")
    for ddir in domain_dirs(root):
        report.domains += 1
        _verify_data(ddir, report)
        cases_dir = ddir / "cases"
        if not cases_dir.is_dir():
            report.error(cases_dir, "missing folder")
            continue
        data_ok = not any(f.level == "error" and f.where.startswith(str(ddir / "data")) for f in report.findings)
        for case_dir in sorted(p for p in cases_dir.iterdir() if p.is_dir()):
            _verify_case(ddir, case_dir, report, run_oracle and data_ok)
        if run_oracle and not data_ok:
            report.error(ddir, "oracle re-run skipped for this domain because its data failed verification")
    if report.domains == 0:
        report.error(root, "no domain folder (with schema.yaml) found")
    return report
