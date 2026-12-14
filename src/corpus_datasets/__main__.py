import sys

from corpus_datasets.cli import main_fetch

raise SystemExit(main_fetch(sys.argv[1:]))
