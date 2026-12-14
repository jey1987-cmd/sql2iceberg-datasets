"""Adapter interface: resolve a source, download it into a cache folder, return where and what revision."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class FetchError(Exception):
    """A fetch failed or was refused; the message says why and what to do."""


@dataclass(frozen=True)
class FetchResult:
    downloaded: Path  # folder holding the downloaded files (the corpus root is found inside it)
    revision: str  # pinned revision actually fetched (commit hash, version number or manifest hash)
    source: str  # the source string as given, e.g. "hf:owner/name"


class Adapter(Protocol):
    scheme: str

    def fetch(self, name: str, dest: Path, *, revision: str | None, allow_unpinned: bool) -> FetchResult:
        """Download ``name`` into ``dest / "download"`` and return the result.

        Must never read, ask for or send credentials; a download that needs a login raises FetchError.
        """


_SCHEME_RE = re.compile(r"^(hf|kaggle):(.+)$")


def parse_source(source: str) -> tuple[str, str]:
    """``hf:owner/name`` -> ("hf", "owner/name"); ``kaggle:owner/name`` likewise; anything else is a local path.

    A Windows path such as ``C:\\corpus`` is a local path: only ``hf:`` and ``kaggle:`` are schemes.
    """
    m = _SCHEME_RE.match(source)
    if m:
        return m.group(1), m.group(2)
    return "local", source


_OWNER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")


def check_owner_name(name: str, scheme: str) -> None:
    if not _OWNER_NAME_RE.match(name):
        raise FetchError(f"{scheme}: expected <owner>/<name>, got {name!r}")


def manifest_hash(folder: Path) -> str:
    """sha256 over the sorted (relative path, sha256 of bytes) pairs of every file under ``folder``."""
    h = hashlib.sha256()
    for p in sorted(x for x in folder.rglob("*") if x.is_file()):
        rel = p.relative_to(folder).as_posix()
        if rel.startswith(".cache/") or "/.cache/" in rel:  # tool caches, not content
            continue
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(p.read_bytes()).hexdigest().encode() + b"\n")
    return h.hexdigest()


def prepare_dest(dest: Path) -> Path:
    """Create ``dest`` (must be new or empty) and return ``dest / "download"``."""
    if dest.exists() and any(dest.iterdir()):
        raise FetchError(f"--dest {dest} is not empty; choose a new or empty folder")
    dest.mkdir(parents=True, exist_ok=True)
    return dest / "download"
