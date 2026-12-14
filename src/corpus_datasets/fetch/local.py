"""Local adapter: a folder on disk (a corpus root, a sql2iceberg checkout, or a folder holding one)."""

from __future__ import annotations

import shutil
from pathlib import Path

from corpus_datasets.fetch.base import FetchError, FetchResult, manifest_hash, prepare_dest


class LocalAdapter:
    scheme = "local"

    def fetch(self, name: str, dest: Path, *, revision: str | None, allow_unpinned: bool) -> FetchResult:
        src = Path(name).expanduser()
        if not src.is_dir():
            raise FetchError(f"local source is not a folder: {src}")
        target = prepare_dest(dest)
        shutil.copytree(src, target, ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv"))
        actual = manifest_hash(target)
        # A local folder has no commit; its revision is a hash of every file, so a pin is still checkable.
        if revision is not None and revision != actual:
            raise FetchError(f"--revision {revision} does not match the folder content (manifest sha256 {actual})")
        return FetchResult(target, actual, f"local:{src.resolve().as_posix()}")
