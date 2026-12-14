"""Optional live checks (marker `live`, run with RUN_LIVE=1). Anonymous: no token, no login, no account.

They download small PUBLIC datasets that have nothing to do with the corpus, and only prove that the
adapters can download anonymously and record the revision. Neither dataset is a corpus, so verification
is expected to report "no corpus found".

* Hugging Face: llamafactory/tiny-supervised-dataset (Apache-2.0, ~140 KB) at a pinned commit.
* Kaggle: uciml/iris version 2 (a few KB).

The environment is isolated first: empty home folder, no KAGGLE_* / HF_* variables, fresh caches, so no
credential file or cached login can be read.
"""

from __future__ import annotations

import json

import pytest

from corpus_datasets.cli import main_fetch

HF_REPO = "llamafactory/tiny-supervised-dataset"
HF_COMMIT = "2ff06c75e01ae4195ed34fe77606e15902ea0b0d"  # looked up anonymously on 2026-12-14
KAGGLE_DATASET, KAGGLE_VERSION = "uciml/iris", "2"

pytestmark = pytest.mark.live


@pytest.fixture()
def anonymous_env(monkeypatch, tmp_path):
    home = tmp_path / "empty_home"
    home.mkdir()
    for var in list(__import__("os").environ):
        if var.startswith(("KAGGLE", "HF_", "HUGGING", "KAGGLEHUB")):
            monkeypatch.delenv(var)
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, str(home))
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf_home"))
    monkeypatch.setenv("KAGGLEHUB_CACHE", str(tmp_path / "kh_cache"))
    monkeypatch.setenv("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
    assert not list(home.iterdir())


def test_hugging_face_anonymous_pinned_download(anonymous_env, tmp_path, capsys):
    pytest.importorskip("huggingface_hub")
    dest = tmp_path / "hf"
    assert main_fetch([f"hf:{HF_REPO}", "--dest", str(dest), "--revision", HF_COMMIT]) == 1  # downloaded, not a corpus
    assert "no corpus found" in capsys.readouterr().err
    m = json.loads((dest / "fetch.json").read_text())
    assert m["revision"] == HF_COMMIT and m["source"] == f"hf:{HF_REPO}" and m["verified"] is False
    assert (dest / "download" / "train.json").is_file()


def test_kaggle_anonymous_download_of_an_unrelated_public_dataset(anonymous_env, tmp_path, capsys):
    pytest.importorskip("kagglehub")
    dest = tmp_path / "kg"
    assert main_fetch([f"kaggle:{KAGGLE_DATASET}", "--dest", str(dest), "--revision", KAGGLE_VERSION]) == 1
    assert "no corpus found" in capsys.readouterr().err
    m = json.loads((dest / "fetch.json").read_text())
    assert m["revision"] == KAGGLE_VERSION and m["verified"] is False
    assert any((dest / "download").iterdir())
