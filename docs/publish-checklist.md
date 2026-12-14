# Publish checklist (manual, for the owner)

Nothing in this file has been done. Claude did not upload, log in, create accounts or
tokens, or post anything. Every step below is yours to run by hand.

Written for: the repository owner, who will follow it step by step.

Docs were read on 2026-12-14. Platform pages change, so re-read each linked page before
you act. Where I could not read a page, the step says **UNVERIFIED**.

## 0. Do not publish until

All boxes must be ticked. If one is not, stop.

- [ ] **sql2iceberg ownership paperwork is finished.** This is yours to handle. Claude
      cannot check it and has not looked at it.
- [ ] **The Thursday group call has happened.** Do not publish before it.
- [ ] You have decided where the code lives and who the named creator is (the exporter
      currently uses creator "Jeyaraman Ramalingam").
- [ ] A sql2iceberg release is chosen and the corpus you publish is exactly that
      release's `tests/corpus` (the card and Croissant `version` must name it).
- [ ] `docs/requests-for-sql2iceberg.md` is decided: either you applied the one-line
      change yourself, or you accept that the Spark tests cannot run against a fetched
      copy (the README says so).
- [ ] You have read the corpus `LICENSE-DATA.md` once more and still agree with CC-BY-4.0.
- [ ] You are logged in to each platform yourself. Claude never uses your credentials.

## 1. Licenses (do not change)

| Part | License |
|---|---|
| Corpus data and case files (`tests/corpus`, Parquet, `expected.csv`, `source.sql`, `oracle.sql`) | CC-BY-4.0 |
| Code (sql2iceberg, `sql2iceberg-croissant`, `sql2iceberg-datasets`) | MIT |

- The data repos on both platforms are **data only**: do not upload the Python code
  (`conftest.py`, `test_corpus*.py`, `tools/`) into them. Link to the GitHub repo instead.
  Putting MIT code next to CC-BY data in one repo is not wrong, but it blurs the license
  statement, so I recommend keeping them apart. Your call.
- Hugging Face identifier: `cc-by-4.0`
  (https://huggingface.co/docs/hub/repositories-licenses, read 2026-12-14).
- Kaggle metadata name: `CC-BY-4.0`
  (https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets_metadata.md).
  **UNVERIFIED:** that the web form dropdown uses the same label; kaggle.com docs pages
  returned no readable text to my fetcher. Check the dropdown yourself.

## 2. Prepare locally (before any upload)

1. Work from a clean checkout of the chosen sql2iceberg release. Check
   `git status` is clean and note the commit hash and version.
2. Verify the corpus offline:
   `python -m corpus_datasets <path-to>/tests/corpus --dest <new-empty-folder>`
   Expect: 4 domains, 37 tables, 64 cases, 0 errors, "verification passed".
   If the corpus has grown since 0.2.6, the numbers differ. Update the card to match.
3. Set the **real `datePublished` and `url`**. The defaults are placeholders:
   - `datePublished` defaults to the export date. Use the actual publication date.
   - `url` defaults to `https://github.com/jey1987-cmd/sql2iceberg/tree/main/tests/corpus`.
     Replace it with the page people will actually use (the dataset page on the
     platform, or keep the GitHub URL if you consider that canonical. Decide on purpose).
   ```
   python -m corpus_croissant export <corpus> --out <staging> \
       --date-published YYYY-MM-DD --dataset-version <release> --url <final-url>
   ```
4. Re-run validation on the files you will publish:
   `python -m corpus_croissant check <corpus> <staging>` and
   `python -m mlcroissant.scripts.validate --jsonld <staging>/croissant.json`
   (and once per `<staging>/<domain>/croissant.json`). All must exit 0 with no errors or
   warnings. Pinned version: mlcroissant 1.1.1.
5. Re-check the file hashes. The Parquet `sha256` values are hashes of the **bytes** of
   the committed files. If you regenerate Parquet, or a text file changes line endings
   (git autocrlf), the hashes are wrong. Upload the same bytes that were hashed.
6. Citation. The `citeAs` field is still `TODO: add a citation. No DOI has been
   assigned yet.` Either leave it as is, or edit it after a DOI exists (see section 6).
   Do not invent a DOI.
7. Final read-through: no private names, no screenshots, no file from outside the corpus.

## 3. Files to upload

Same set on both platforms.

```
LICENSE-DATA.md
README.md                  (corpus README; on Hugging Face the dataset card replaces this name, see below)
croissant.json             (top-level index, from <staging>)
finance/ healthcare_claims/ logistics/ retail/
    schema.yaml
    croissant.json         (from <staging>/<domain>/)
    data/*.parquet
    data/checksums.json
    cases/<case-id>/{case.yaml, source.sql, oracle.sql, expected.csv}
```

Keep the folder layout exactly. The tooling and the Croissant `contentUrl` values are
relative paths. After staging the final tree, re-run step 2.2 against the staged folder,
then run the `check` and `validate` commands from step 2.4 once more. If a file does not
resolve, stop and do not upload.

## 4. Hugging Face dataset repo

Sources: https://huggingface.co/docs/hub/datasets-adding,
https://huggingface.co/docs/hub/repositories-getting-started,
https://huggingface.co/docs/hub/datasets-cards,
https://huggingface.co/docs/hub/storage-limits,
https://huggingface.co/docs/hub/datasets-data-files-configuration (all read 2026-12-14).

1. Log in on huggingface.co yourself. Choose the owner (personal account or an
   organization you control).
2. **New Dataset**: pick a name, set visibility. Start **private**, check it, then make it
   public.
3. Upload (any one of these):
   - Web: **Files and versions**, **Add file**, drag and drop.
   - CLI: `hf auth login`, then `hf upload <owner>/<name> <staging-tree> --repo-type dataset`.
   - Git: clone `https://huggingface.co/datasets/<owner>/<name>`, copy files, `git add`,
     `git commit`, `git push`. The docs say to use `git-xet` for files over 10 MB.
4. Limits that matter for this layout (storage-limits page): recommended under 100k
   files per repo, under 10k entries per folder, and about 50 to 100 files per manual
   commit. The corpus has a few hundred files, so this is fine, but upload in several
   commits if the web form struggles. The page states no web-upload size limit.
5. **Dataset card**: the `README.md` of the HF repo is the dataset card (the docs create it
   with **Create Dataset Card**). The Hub's metadata block is YAML at the top. The corpus
   README can be kept as `CORPUS_README.md` if you want to preserve it.
6. **The Croissant file.** The Hub generates its own Croissant for datasets it can convert
   to Parquet (https://huggingface.co/docs/dataset-viewer/croissant, endpoint
   `/api/datasets/{repo}/croissant`). It describes Parquet files and one RecordSet per
   subset, with one field per column.
   - **My inference, not stated in the docs:** it cannot hold our `cases` table (case
     metadata plus linked SQL and expected-result files), the keys and foreign keys from
     `schema.yaml`, or the row-content checksums. So the full Croissant files from step 2
     ship **alongside** it as plain files in the repo. Look at the auto-generated one in
     your browser after upload and check this yourself.
   - **UNVERIFIED:** whether the Hub recognises or ignores a `croissant.json` you upload.
     The docs I read do not say. Treat our file as a normal repo file, and say in the card
     that it is the complete description.
   - The Hub auto-generation will not necessarily work on this layout (many small
     Parquet files, SQL and CSV files in the same repo). The data-files page says there
     are no constraints on repository structure but the viewer needs split or config
     YAML to detect files. If the Hub's Croissant or viewer is empty or odd, that is
     expected, not a bug in our files. Record it in the log.
7. Open the dataset page and confirm: license shows CC-BY-4.0, the card renders, files are
   present, the Hub Croissant link works (or note that it does not).

### Dataset card text (HF `README.md`)

Edit the bracketed parts. Do not add claims you have not checked.

````markdown
---
license: cc-by-4.0
pretty_name: sql2iceberg domain corpus
tags:
- sql
- synthetic
- mlcroissant
---

# sql2iceberg domain corpus

Synthetic, public data and a set of SQL test cases (Snowflake, PostgreSQL and Oracle
sources) for checking SQL-to-PySpark conversion done with the open-source
[sql2iceberg](https://github.com/jey1987-cmd/sql2iceberg) package.

- Version: [release, e.g. 0.2.6], corpus format_version 1.
- Domains: finance, healthcare_claims, logistics, retail.
- Contents: [37] tables as Parquet, [64] cases. Each case has `source.sql`, `oracle.sql`
  (an engine-neutral equivalent used as the oracle), `expected.csv` and `case.yaml`.
- Case outcomes: [51] pass and [13] expected failures (strict xfail), each with a reason
  in `case.yaml`. These are known conversion limits, kept on purpose.

## What it is for

Pick a domain, convert the case SQL with sql2iceberg, run the result on Spark, and compare
with `expected.csv`. It is a test corpus, not a benchmark and not real data.

## Files

[Describe the folder layout from section 3 of the checklist in 5 lines.]

## Croissant metadata

The full Croissant 1.1 description is in `croissant.json` (top level) and
`<domain>/croissant.json`. It includes the keys, the foreign keys declared in
`schema.yaml`, file checksums and the `cases` table. The auto-generated Croissant on this
page may describe only the Parquet tables.

Known limits of the Croissant files: three record sets (retail.order_items,
retail.returns, logistics.shipment_events) cannot be joined by mlcroissant 1.1.1; the
Parquet sha256 values are hashes of these exact files; the tooling was tested on Windows
only.

## Checking a download

The tool `corpus-test` from the sql2iceberg-datasets repo [add its link; the package is
not on PyPI] verifies the checksums, case files and expected results offline. It does
not run the Spark tests.

## License

Data and case files: CC-BY-4.0. Code in the linked repositories: MIT.

## Citation

[TODO: add a citation. No DOI has been assigned yet.]

## Built with AI assistance

Tooling and documentation for this dataset were written with AI assistance and reviewed by
the author.
````

## 5. Kaggle dataset

Sources: https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md,
https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets_metadata.md,
https://github.com/Kaggle/kaggle-cli/blob/main/docs/tutorials.md (read 2026-12-14).
**The kaggle.com docs pages returned no readable text to my fetcher, so the web-form
steps, size limits, Croissant handling and DOI behaviour are UNVERIFIED.** Read
https://www.kaggle.com/docs/datasets yourself before you start.

### Web form (UNVERIFIED steps)

1. Log in yourself. Create a new dataset, set the title, subtitle, description, license
   (look for CC-BY-4.0), tags, and visibility. Start **private**.
2. Upload the tree from section 3. Check whether the form keeps the subfolders. If it
   flattens or rejects them, use the CLI or upload a single archive and say so in the
   description.

### CLI route (documented in kaggle-cli)

1. Authenticate yourself (`kaggle auth login`, or the token method described in the
   kaggle-cli README). Claude never does this.
2. `kaggle datasets init -p <staging-tree>` creates `dataset-metadata.json`. Edit:
   ```json
   {
     "title": "sql2iceberg domain corpus",
     "id": "<your-kaggle-username>/<slug>",
     "licenses": [{"name": "CC-BY-4.0"}]
   }
   ```
   `title` must be 6 to 50 characters, the slug 3 to 50, `subtitle` 20 to 80 when given.
   Exactly one license entry; only `name` is read. Add `subtitle` and `description`
   (reuse the card text above, without the YAML block).
3. **Subfolders:** the documented default `-r skip` ignores subdirectories. This corpus
   is nested, so use `-r zip` or `-r tar`. The docs do not say which is better; try
   `-r tar`, then look at what the page shows.
4. **Tabular conversion:** by default Kaggle converts tabular files to CSV. Pass
   `--keep-tabular` (`-t`) so Parquet and `expected.csv` stay as uploaded. The docs do not
   say whether Parquet is converted at all, so confirm in the file list afterwards.
5. Create it private first: `kaggle datasets create -p <staging-tree> -t -r tar`.
   Check the result, then make it public (web UI, or `--public` on creation if you are
   sure). New versions later: `kaggle datasets version -p <tree> -m "<notes>" -t -r tar`.
6. **Croissant on Kaggle.** The MLCommons README
   (https://github.com/mlcommons/croissant/blob/main/README.md) says Kaggle embeds Croissant
   in dataset pages and has an "Export metadata as Croissant" button. I could not confirm
   that on kaggle.com, and I could not find out whether you can upload your own. So:
   ship `croissant.json` and the domain files as ordinary dataset files, and note in the
   description that they are the complete description. After publishing, open the Kaggle
   export and compare it with ours. Record the difference in the log.
7. Check the dataset page: license, files, description, the visibility you intended.

## 6. After publishing

- Open each platform as a logged-out visitor (private window) and check the page loads and
  the license shows.
- Download the dataset anonymously and verify it:
  `python -m corpus_datasets hf:<owner>/<name> --revision <commit> --dest <new-folder>`
  (Hugging Face needs the 40-character commit hash; Kaggle needs a version number:
  `kaggle:<owner>/<name> --revision <N>`). Expect "verification passed". This is the first
  time the adapters see a real corpus upload. If it fails, record it in the log and tell
  me.
- Re-run `mlcroissant.scripts.validate` on the files **as downloaded**.
- DOI: neither platform's DOI behaviour was verified. If you get a DOI (from the platform
  or from another service you choose), update `citeAs` in the Croissant files and the card,
  re-run `export` and `validate`, and publish a new version. Never invent one.
- Update the sql2iceberg README only if you want to link to the datasets. That repo
  stays generic: it does not mention Croissant, MLCommons, Hugging Face or Kaggle.

## 7. Adoption log

Keep a plain table or spreadsheet. One row per observation, with the date. Record only what
you saw yourself.

| What | Record |
|---|---|
| Publication | Date and time, platform, repo URL, version or commit hash, public/private |
| Downloads | Counter as shown on the page, platform, date read (I did not verify where each platform shows download counts) |
| Likes, stars, views | Same: value and date |
| Issues and discussions | Link, date opened, who (as shown), topic, your reply date, resolved or not |
| Pull requests or forks | Link, date |
| Mentions | URL of any post, paper, README, course or repo that cites or uses the data, date found, how you found it |
| Dataset-search indexing | Date you first found it in a dataset search engine, and the query used |
| Problems | Upload failures, Croissant differences, viewer errors, validation failures, with date |
| Fixes | New version or commit, date, reason |

Check at least on day 1, day 7, day 30. Keep screenshots only if they contain no private
information.

## 8. Not verified in this checklist

- Kaggle web-form steps, dropdown label, size and file-count limits, Croissant handling,
  DOI behaviour (kaggle.com docs unreadable to my fetcher).
- Whether Hugging Face recognises a user-uploaded `croissant.json`.
- Whether the Hub's auto-generated Croissant works on this folder layout.
- Download-counter locations on either platform.
- Everything was tested on Windows only.
- The Spark tests have not been run against a fetched copy.
