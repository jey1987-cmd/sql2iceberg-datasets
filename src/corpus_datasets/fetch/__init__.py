"""Source adapters: local folder, Kaggle, Hugging Face."""

from corpus_datasets.fetch.base import Adapter, FetchError, FetchResult, parse_source
from corpus_datasets.fetch.huggingface import HuggingFaceAdapter
from corpus_datasets.fetch.kaggle import KaggleAdapter
from corpus_datasets.fetch.local import LocalAdapter

ADAPTERS: dict[str, type] = {"local": LocalAdapter, "kaggle": KaggleAdapter, "hf": HuggingFaceAdapter}


def get_adapter(source: str) -> tuple[Adapter, str]:
    scheme, name = parse_source(source)
    return ADAPTERS[scheme](), name


__all__ = ["ADAPTERS", "Adapter", "FetchError", "FetchResult", "get_adapter", "parse_source"]
