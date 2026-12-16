# Requests for sql2iceberg

Status: the owner approved this change. It is applied on a local branch `corpus-dir-env` of the sql2iceberg checkout (not pushed, not released). `corpus-test --sql2iceberg <checkout>` uses it.

## 1. Let the corpus tests read a corpus from another folder (needed for `corpus-test` to run them)

**Why.** `corpus-test <dir>` should run sql2iceberg's own corpus tests (converted SQL and generated PySpark, on Spark) against a corpus fetched from elsewhere. Today they cannot: `tests/corpus/tools/corpus_lib.py` fixes the corpus folder to its own location,

```python
CORPUS = Path(__file__).resolve().parent.parent
```

and `case_dirs()`, `data_dir()`, `load_schema()` and the fixtures in `tests/corpus/conftest.py` all derive from it. Checked against sql2iceberg 0.2.6 (commit `d2df312`); `conftest.py` has no option for a corpus path.

**Minimal change** (one line, plus the import it needs). In `tests/corpus/tools/corpus_lib.py`:

```python
import os
...
CORPUS = Path(os.environ.get("SQL2ICEBERG_CORPUS_DIR") or Path(__file__).resolve().parent.parent)
```

With the variable unset nothing changes. With it set, the existing tests would use that folder. Known limits even with the change: `test_seed_data_regenerates_identically` regenerates data with sql2iceberg's own generator, so it only passes when the fetched corpus was produced by the same generator version; the test modules `test_corpus.py` and `test_corpus_pyspark.py` also take the test ids from the folder, which is what is wanted.

**What `corpus-test` does until then.** Offline checks only: `format_version`, row counts and row-content checksums, the four files of each case folder, `case.yaml` consistency (all source dialects, strict xfail needs a reason) and a fresh DuckDB run of every `oracle.sql` against `expected.csv`. It says on every run that the Spark tests were not run.

Tested on the branch: with the variable unset the corpus tests behave as before (256 passed, 6 xfailed, Spark tests skipped, Windows, no pyspark); with it pointing at a copy that has one case removed they see 63 cases instead of 64. The Spark tests also ran with it (WSL Ubuntu, Python 3.13, pyspark 4.1.4, Java 17, Iceberg 1.12.0 jar) on a fetched copy of the corpus: 410 passed, 45 xfailed, 0 skipped.
