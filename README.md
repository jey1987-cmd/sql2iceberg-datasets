# corpus-datasets

Fetch, verify and test the synthetic SQL migration corpus of [sql2iceberg](https://github.com/jey1987-cmd/sql2iceberg) (`tests/corpus`) from a **local folder**, **Kaggle** or **Hugging Face**. It extends sql2iceberg without modifying it, and sql2iceberg does not know about it.

Built with AI assistance (Claude). Code is MIT licensed. The corpus data keeps its own license (CC-BY-4.0); this repo does not relicense it.

Status: Phase 2. Nothing has been published or uploaded, and no corpus exists on Kaggle or Hugging Face yet, so those two adapters are tested with fixtures (see "What was tested").

## Use

```
pip install -e ".[oracle,kaggle,hf]"        # extras: duckdb, kagglehub==1.0.3, huggingface_hub==2.7.0
python -m corpus_datasets fetch ...          # same as the corpus-fetch command

corpus-fetch <source> --dest <dir> [--revision <pin>] [--allow-unpinned] [--skip-oracle]
corpus-test  <dir> [--skip-oracle] [--sql2iceberg <checkout>]
```

`<source>` is a local folder, `hf:<owner>/<name>` or `kaggle:<owner>/<name>`.

| Adapter | Pin (`--revision`) | Without a pin | Credentials |
|---|---|---|---|
| local folder | optional: the manifest sha256 printed by an earlier fetch | records the manifest hash | none |
| `hf:` | a 40-character commit hash | **refused**; `--allow-unpinned` resolves `main` to its commit and records that | none: every call passes `token=False` |
| `kaggle:` | a dataset version number | **refused**; `--allow-unpinned` fetches the latest version and records the number kagglehub reports | none: never calls `kagglehub.login`, never reads a token. If Kaggle asks for a login the command stops and says so |

`corpus-fetch` copies the download to `<dest>/download`, finds the corpus root inside it (the folder itself, `tests/corpus`, or a folder up to four levels down; two candidates at one depth is an error), verifies it, and writes `<dest>/fetch.json` (source, pinned revision, verification result). If verification fails it reports every failure, says "nothing was run", and exits 1.

`corpus-test <dir>` takes a corpus root, a sql2iceberg checkout, or a fetch `--dest` folder and runs the same verification.

## What verification checks

For every domain and case, for **all source dialects** (snowflake, postgres, oracle; an unknown dialect is accepted with a warning) and both outcomes (`pass`, strict `xfail`):

- `format_version` 1 in `schema.yaml` and every `case.yaml`; other versions fail;
- `data/checksums.json` lists exactly the tables of `schema.yaml`; each Parquet file exists, has the schema's columns, the recorded row count and the recorded row-content hash (the algorithm of sql2iceberg's `table_checksum`, re-implemented from reading it);
- each case folder has `case.yaml`, `source.sql`, `oracle.sql` and `expected.csv`; `case.yaml` id and domain match their folders; `expected_outcome` is pass or xfail; an xfail case has a non-empty `xfail_reason` and a pass case has none;
- `expected.csv` equals a fresh DuckDB run of `oracle.sql` on the Parquet data (fresh database per case; comparison rules re-implemented from sql2iceberg's `corpus_lib.py`);
- a folder with data or cases but no `schema.yaml` is an error, not silently skipped.

## What was tested (2026-12-14, Windows 11, Python 3.12, offline)

- 101 tests pass, 2 live tests skipped by default.
- **Local adapter, end to end on the real corpus** (sql2iceberg 0.2.6): 4 domains, 37 tables, 64 cases (42 Snowflake, 11 PostgreSQL, 11 Oracle; 51 pass, 13 strict xfail, all with a reason), all 64 `expected.csv` equal a fresh DuckDB run, 0 errors, 0 warnings.
- Failures that fail clearly, on fixtures and on a damaged copy of the real corpus: corrupted checksum, changed data, wrong row count or columns, unsupported `format_version` (schema and case), each missing file, wrong `expected.csv`, failing `oracle.sql`, xfail without reason, inconsistent ids, missing `schema.yaml`.
- **Kaggle and Hugging Face adapters: fixtures only** (a fake `kagglehub` and a fake `huggingface_hub` serving a toy corpus in three layouts: corpus root, repo checkout, nested folder). They check pinning, refusal of unpinned requests before any network call, `token=False`, the recorded revision, and the stop-on-login behaviour.
- **Live checks (optional, `RUN_LIVE=1`, both passed once)**, run with an empty home folder and no KAGGLE_*/HF_* variables:
  - Hugging Face: `llamafactory/tiny-supervised-dataset` (Apache-2.0, ~140 KB) at commit `2ff06c75e01ae4195ed34fe77606e15902ea0b0d`, anonymous, `token=False`.
  - Kaggle: `uciml/iris` version 2.

  Neither is a corpus. **They only prove that anonymous, pinned download works and that the revision is recorded**; verification correctly reports "no corpus found". Nothing proves yet that a real corpus uploaded to either site would verify.

## What is not covered

- **sql2iceberg's own tests run only with `--sql2iceberg <checkout>`.** That runs `pytest tests/corpus` in the checkout with `SQL2ICEBERG_CORPUS_DIR` set to the corpus, so the converted-SQL checks use the fetched corpus. It needs a sql2iceberg that reads that variable (the change in [`docs/requests-for-sql2iceberg.md`](docs/requests-for-sql2iceberg.md); sql2iceberg 0.2.6 does not have it yet). The Spark tests are skipped, and reported as skipped, unless pyspark, Java 17 and the Iceberg runtime jar (`ICEBERG_JAR`) are present. Run once in WSL Ubuntu (Python 3.13, pyspark 4.1.4, Temurin 17, `iceberg-spark-runtime-4.1_2.13-1.12.0`) on a corpus fetched into a separate folder: 410 passed, 45 xfailed, 0 skipped, 51 deselected (the full-size `corpus_full` runs, which sql2iceberg only runs with `-m corpus_full`), 169 s. Not yet run on Windows or macOS. Without the flag, `corpus-test` runs offline checks only and says so on every run.
- Converting `source.sql` is not checked here; only the corpus files and the independent oracle are.
- Only format_version 1. Gated or private Hugging Face and Kaggle datasets are out of scope (they need a login).
- Tested on Windows only. pyarrow needs `tzdata` there for time-zone columns (a dependency on Windows).
- The re-implemented checksum and comparison rules follow sql2iceberg 0.2.6; a later version that changes them would need this tool updated.
- The Croissant exporter is a separate project (`sql2iceberg-croissant`).

## Sources

kagglehub 1.0.3 (installed API; anonymous download of a public dataset verified), huggingface_hub 2.7.0 (`token=False` in `utils/_headers.py`, `snapshot_download`, `HfApi.dataset_info`), sql2iceberg 0.2.6 `tests/corpus` (read only). Details: [`docs/prior-art-and-spec-notes.md`](docs/prior-art-and-spec-notes.md).
