"""Hugging Face adapter (huggingface_hub 2.7.0): public datasets only, anonymous, pinned to a commit hash.

Checked in the installed library on 2026-12-14: ``token=False`` means no token is sent and none is looked up
(``huggingface_hub/utils/_headers.py``, ``get_token_to_send``). Every call below passes ``token=False``.
``snapshot_download(repo_id, repo_type="dataset", revision=<commit>, local_dir=...)`` downloads one revision;
``HfApi().dataset_info(repo_id, revision=..., token=False).sha`` resolves a branch to a commit.

Unpinned requests (no 40-character commit hash) are refused unless ``allow_unpinned`` is set; then the branch
is resolved to its commit first and that commit is what gets downloaded and recorded.
"""

from __future__ import annotations

import re
from pathlib import Path

from corpus_datasets.fetch.base import FetchError, FetchResult, check_owner_name, prepare_dest

_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


class HuggingFaceAdapter:
    scheme = "hf"

    def fetch(self, name: str, dest: Path, *, revision: str | None, allow_unpinned: bool) -> FetchResult:
        check_owner_name(name, "hf")
        pinned = revision is not None and bool(_COMMIT_RE.match(revision))
        if not pinned and not allow_unpinned:
            raise FetchError(
                f"hf:{name} is not pinned to a commit. Pass --revision <40-character commit hash>, "
                "or --allow-unpinned to resolve the branch to its current commit and record that."
            )
        try:
            import huggingface_hub as hub
        except ImportError as exc:
            raise FetchError("huggingface_hub is not installed: pip install 'corpus-datasets[hf]'") from exc
        target = prepare_dest(dest)
        try:
            sha = hub.HfApi().dataset_info(name, revision=revision or "main", token=False).sha
            if not sha or not _COMMIT_RE.match(sha):
                raise FetchError(f"Hugging Face did not return a commit hash for {name} (got {sha!r})")
            if pinned and sha != revision:
                raise FetchError(f"asked for commit {revision} but the Hub resolved {sha}")
            hub.snapshot_download(
                repo_id=name, repo_type="dataset", revision=sha, local_dir=target, token=False
            )
        except FetchError:
            raise
        except Exception as exc:
            raise FetchError(_explain(name, exc)) from exc
        return FetchResult(target, sha, f"hf:{name}")


def _explain(name: str, exc: Exception) -> str:
    kind = type(exc).__name__
    if kind in ("GatedRepoError", "RepositoryNotFoundError") or "401" in str(exc) or "403" in str(exc):
        return (
            f"Hugging Face did not allow an anonymous download of {name} ({kind}). It may be gated, private "
            "or misspelled. This tool never uses a token: stop here and fetch the data yourself, "
            "then use the local adapter."
        )
    return f"Hugging Face download of {name} failed: {kind}: {exc}"
