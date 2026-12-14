"""Kaggle adapter (kagglehub 1.0.3).

Verified 2026-12-14 with kagglehub 1.0.3: ``kagglehub.dataset_download("uciml/iris/versions/2")`` works for a
public dataset with no credentials (empty home folder, no KAGGLE_* variables). Handle format
``owner/dataset[/versions/N]``; the returned path ends in ``versions/N``.

This module never reads, asks for or creates credentials and never calls ``kagglehub.login``. If Kaggle
refuses an anonymous download, the adapter stops with a message instead of looking for a token.
Tests use a fake ``kagglehub``; the only live check downloads an unrelated public dataset.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from corpus_datasets.fetch.base import FetchError, FetchResult, check_owner_name, prepare_dest

_VERSION_RE = re.compile(r"^[0-9]+$")
_VERSION_IN_PATH_RE = re.compile(r"versions[/\\](\d+)(?:[/\\]|$)")


class KaggleAdapter:
    scheme = "kaggle"

    def fetch(self, name: str, dest: Path, *, revision: str | None, allow_unpinned: bool) -> FetchResult:
        check_owner_name(name, "kaggle")
        if revision is None and not allow_unpinned:
            raise FetchError(
                f"kaggle:{name} is not pinned. Pass --revision <version number> (the dataset version on Kaggle), "
                "or --allow-unpinned to fetch the latest version and record which one it was."
            )
        if revision is not None and not _VERSION_RE.match(revision):
            raise FetchError(f"--revision for Kaggle must be a version number, got {revision!r}")
        try:
            import kagglehub
        except ImportError as exc:
            raise FetchError("kagglehub is not installed: pip install 'corpus-datasets[kaggle]'") from exc
        handle = f"{name}/versions/{revision}" if revision else name
        target = prepare_dest(dest)
        try:
            cached = kagglehub.dataset_download(handle)
        except Exception as exc:
            raise FetchError(_explain(name, exc)) from exc
        found = _VERSION_IN_PATH_RE.search(str(cached))
        if not found:
            raise FetchError(f"kagglehub returned {cached!r}, which does not show the dataset version; not recording it")
        version = found.group(1)
        if revision is not None and version != revision:
            raise FetchError(f"asked for version {revision} but kagglehub returned version {version}")
        shutil.copytree(cached, target)
        return FetchResult(target, version, f"kaggle:{name}")


def _explain(name: str, exc: Exception) -> str:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    text = f"{type(exc).__name__}: {exc}"
    if status == 404:
        return f"Kaggle has no public dataset {name} at that version ({text})"
    message = str(exc).lower()
    if status in (401, 403) or "credential" in message or "unauthori" in message or "log in" in message:
        return (
            f"Kaggle did not allow an anonymous download of {name} ({text}). It may need a login or be private. "
            "This tool never asks for or reads credentials: stop here and fetch the data yourself, "
            "then use the local adapter."
        )
    return f"Kaggle download of {name} failed: {text}"
