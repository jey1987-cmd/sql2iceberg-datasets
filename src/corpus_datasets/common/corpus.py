"""Locate a sql2iceberg corpus inside a downloaded folder (read-only).

Corpus layout (sql2iceberg ``tests/corpus``, format_version 1):

    <corpus root>/<domain>/schema.yaml
    <corpus root>/<domain>/data/<table>.parquet, checksums.json
    <corpus root>/<domain>/cases/<id>/{case.yaml, source.sql, oracle.sql, expected.csv}
"""

from __future__ import annotations

from pathlib import Path

SUPPORTED_FORMAT_VERSIONS = frozenset({1})
CASE_FILES = ("case.yaml", "source.sql", "oracle.sql", "expected.csv")
MAX_DEPTH = 4  # how far below the downloaded folder to look for the corpus root


class CorpusNotFoundError(Exception):
    """No corpus root (a folder holding domain folders with a schema.yaml) was found."""


def domain_dirs(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir() and (p / "schema.yaml").is_file())


def find_corpus_root(base: Path) -> Path:
    """Return the corpus root inside ``base``.

    ``base`` itself, ``base/tests/corpus``, or any folder up to MAX_DEPTH below it that directly holds
    domain folders. The shallowest match wins; two matches at the same depth are an error, not a guess.
    """
    base = base.resolve()
    if not base.is_dir():
        raise CorpusNotFoundError(f"not a folder: {base}")
    level = [base]
    for _ in range(MAX_DEPTH + 1):
        hits = [d for d in level if domain_dirs(d)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise CorpusNotFoundError(
                "more than one corpus root at the same depth, pass the exact folder: "
                + ", ".join(str(h) for h in hits)
            )
        level = sorted(
            c for d in level for c in d.iterdir() if c.is_dir() and not c.name.startswith(".")
        )
        if not level:
            break
    raise CorpusNotFoundError(
        f"no corpus found under {base}: expected folders that contain <domain>/schema.yaml"
    )
