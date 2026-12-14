"""Re-run a case's oracle.sql in DuckDB and compare it with expected.csv.

The rules (statement splitting, value canonical form, tolerance, order handling) were read from
sql2iceberg ``tests/corpus/tools/corpus_lib.py`` and re-implemented here; nothing is imported from
sql2iceberg. DuckDB is an optional dependency (extra: ``oracle``).
"""

from __future__ import annotations

import csv
import datetime as dt
from decimal import Decimal, InvalidOperation
from pathlib import Path

NULL_TOKEN = r"\N"


def split_statements(sql: str) -> list[str]:
    """Split a SQL file into statements; quotes and ``--`` comments are respected."""
    out, cur, quote = [], [], None
    i = 0
    while i < len(sql):
        ch = sql[i]
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch == "-" and sql[i : i + 2] == "--":
            j = sql.find("\n", i)
            i = len(sql) if j < 0 else j
            continue
        elif ch == ";":
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur).strip())
    return [s for s in out if s]


def canon(v) -> str:
    if v is None:
        return NULL_TOKEN
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, dt.datetime):
        if v.tzinfo is not None:
            return v.astimezone(dt.timezone.utc).isoformat(sep=" ")
        return v.isoformat(sep=" ")
    if isinstance(v, dt.date):
        return v.isoformat()
    return str(v)


def _num(s: str):
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _cell_equal(actual, expected: str, tol: float) -> bool:
    if actual is None or expected == NULL_TOKEN:
        return actual is None and expected == NULL_TOKEN
    if isinstance(actual, (int, float, Decimal)) and not isinstance(actual, bool):
        e = _num(expected)
        if e is None:
            return False
        a = Decimal(str(actual)) if isinstance(actual, float) else Decimal(actual)
        if a == e:
            return True
        return tol > 0 and abs(a - e) <= Decimal(str(tol)) * max(Decimal(1), abs(e))
    return canon(actual) == expected


def _sort_key(s: str):
    if s == NULL_TOKEN:
        return (2, Decimal(0), "")
    n = _num(s)
    if n is not None and n.is_finite():
        return (0, n.quantize(Decimal("0.000001")), "")
    return (1, Decimal(0), s)


def compare(cols, rows, exp_cols, exp_rows, *, order_sensitive: bool, tol: float = 0.0) -> list[str]:
    """Differences between an oracle result and expected.csv content (empty list = equal)."""
    if len(cols) != len(exp_cols):
        return [f"column count {len(cols)} != expected {len(exp_cols)} ({list(cols)} vs {list(exp_cols)})"]
    diffs = [
        f"column name {a!r} != expected {b!r}" for a, b in zip(cols, exp_cols) if a.lower() != b.lower()
    ]
    if len(rows) != len(exp_rows):
        diffs.append(f"row count {len(rows)} != expected {len(exp_rows)}")
    if diffs:
        return diffs
    if order_sensitive:
        pairs = list(zip(rows, exp_rows))
    else:
        pairs = list(
            zip(
                sorted(rows, key=lambda r: tuple(_sort_key(canon(v)) for v in r)),
                sorted(exp_rows, key=lambda r: tuple(_sort_key(x) for x in r)),
            )
        )
    for i, (r, e) in enumerate(pairs):
        for j, (a, b) in enumerate(zip(r, e)):
            if not _cell_equal(a, b, tol):
                diffs.append(f"row {i} col {exp_cols[j]}: got {canon(a)!r}, expected {b!r}")
                if len(diffs) >= 5:
                    return diffs
    return diffs


def read_expected(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if not rows:
        raise ValueError(f"{path} is empty (a header row is required)")
    return rows[0], rows[1:]


def connect_seed(domain_dir: Path):
    """In-memory DuckDB holding every Parquet table of the domain, session time zone UTC."""
    import duckdb  # optional dependency

    con = duckdb.connect(":memory:")
    con.execute("SET TimeZone = 'UTC'")
    for f in sorted((domain_dir / "data").glob("*.parquet")):
        con.execute(f"CREATE TABLE \"{f.stem}\" AS SELECT * FROM read_parquet('{f.as_posix()}')")
    return con


def run_oracle(con, oracle_sql: str) -> tuple[list[str], list[tuple]]:
    cur = None
    for stmt in split_statements(oracle_sql):
        cur = con.execute(stmt)
    if cur is None:
        raise ValueError("oracle.sql contains no statement")
    return [d[0] for d in cur.description], cur.fetchall()
