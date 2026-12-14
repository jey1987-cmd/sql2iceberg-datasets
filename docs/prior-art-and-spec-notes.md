# Prior art and spec notes (Phase 0) - fetch/verify/test repo

Written 2026-12-13. Facts below come from the sources cited or from the library installed in a scratch venv on this date. Items marked **UNVERIFIED** were not checked and must be confirmed in Phase 1 before code relies on them.

## Croissant spec
- Current spec found: **1.1**, published 2026-01-29, canonical URI `http://mlcommons.org/croissant/1.1`. Source: <https://docs.mlcommons.org/croissant/docs/croissant-spec-1.1.html>, announcement <https://mlcommons.org/2026/02/croissant-1-1-standard/>. Only one search was run; a newer version was not ruled out.
- Spec is licensed CC BY-ND 4.0 (do not copy its text into this repo; link to it).
- **UNVERIFIED** (read the spec text in Phase 1): required dataset properties, exact FileObject / FileSet / RecordSet / Field / key / foreignKey syntax, `sha256` and `license` properties.
- **UNVERIFIED but expected**: Croissant describes files and record sets (rows and typed fields). It has no concept of table-format metadata (Iceberg schemas, partition specs, snapshots). Phase 1 must confirm and record the result in `croissant-gaps.md`.

## mlcroissant
- Installed from PyPI: **mlcroissant 1.1.1** (pip, Python venv, 2026-12-13).
- Public API seen via `dir()`: `Dataset`, `Metadata`, `FileObject`, `FileSet`, `RecordSet`, `Field`, `Source`, `Records`, `Issues`, `ValidationError`, `Organization`, `Person`, `CreativeWork`.
- CLI subcommands (from its own usage error): `validate`, `load`, `visualize`, `documentation`. There is no `--help`.
- The package defines both `V_1_0` and `V_1_1` conformsTo URIs (`mlcroissant/_src/core/context.py`).
- Pin: `mlcroissant==1.1.1` (tested). Backward-incompatible changes: **UNVERIFIED**, check the changelog in Phase 1.

## Hugging Face
- Hub serves auto-generated Croissant at `https://huggingface.co/api/datasets/<owner>/<name>/croissant`; dataset-viewer backend is `datasets-server.huggingface.co`. Source: <https://huggingface.co/docs/dataset-viewer/croissant>.
- It is generated from Parquet conversion and maps only a few card fields (name, description, license, creator, keywords, url) per a Hub discussion. It cannot carry our cases RecordSet. Source: <https://huggingface.co/datasets/laion/Scientific-Summaries/discussions/2>.
- Installed `huggingface_hub 2.7.0`. Anonymous download at a pinned commit hash via `snapshot_download(repo_type="dataset", revision=<sha>)`: **UNVERIFIED**, to be tested in the kaggle/fetch repo only if the HF adapter is added.

## Kaggle (relevant to the fetch repo; noted here for completeness)
- **Verified today:** `kagglehub 1.0.3`, `dataset_download("uciml/iris")` succeeded with no credentials (empty HOME, no KAGGLE_* env vars, so no credential file could be read). Public downloads therefore work anonymously with this version. Private or consent-gated datasets are documented to need auth (<https://github.com/Kaggle/kagglehub>); not tested.

## Existing tools relevant to fetching
- Neither `kagglehub` nor `huggingface_hub` knows the sql2iceberg corpus format; they only download. Verification (sha256 vs `checksums.json`, `format_version`, four files per case, DuckDB re-run of `oracle.sql`) and running the corpus tests are the new work here.
- A Croissant exporter lives in the sibling repo `sql2iceberg-croissant` (see its notes for Croissant Baker). No tool found that verifies this corpus after download. Searched only the above; not exhaustive.

## Repo split decision (pending user confirmation)
This repo: `local` and `kaggle` adapters. HF adapter deferred. Kaggle adapter can use `kagglehub` anonymously for public datasets (verified above), so it can be live-tested without credentials if a public corpus dataset existed; none exists yet, so tests use a local fixture.

## Addendum 2026-12-14
Pinned: `kagglehub==1.0.3`, `huggingface_hub` 2.7.0 (installed; version to be pinned after the live HF check). Croissant details and the Croissant Baker comparison are in the sibling repo `sql2iceberg-croissant/docs/prior-art-and-spec-notes.md`. Decisions (2026-12-14): HF adapter included (fixture tests plus one optional `live` test at a pinned commit, anonymous); Kaggle adapter tested with a local fixture only, and its live check (unrelated public dataset) only proves anonymous download works.

## Addendum 2026-12-14 (Phase 2): verified in the installed libraries
- huggingface_hub 2.7.0: `token=False` sends no token and looks none up (`huggingface_hub/utils/_headers.py`, `get_token_to_send`). `snapshot_download(repo_id, repo_type="dataset", revision=<sha>, local_dir=..., token=False)` and `HfApi().dataset_info(repo_id, revision=..., token=False).sha` are the calls used. Anonymous pinned download passed the live check on `llamafactory/tiny-supervised-dataset` at `2ff06c75e01ae4195ed34fe77606e15902ea0b0d` (the Hub prints a warning that unauthenticated requests have lower rate limits).
- kagglehub 1.0.3: `dataset_download(handle, path=None, *, force_download=False, output_dir=None)`; handle `owner/name/versions/N`; the returned cache path ends in `versions/N`. Anonymous download of `uciml/iris/versions/2` passed the live check with an empty home folder and no Kaggle variables.
- sql2iceberg 0.2.6 corpus tests cannot take a corpus path (`corpus_lib.CORPUS` is fixed to its own folder): see `requests-for-sql2iceberg.md`.
- Corpus at 0.2.6: 64 cases (42 snowflake, 11 postgres, 11 oracle), 51 pass and 13 strict xfail (12 PostgreSQL/Oracle plus 1 Snowflake).
