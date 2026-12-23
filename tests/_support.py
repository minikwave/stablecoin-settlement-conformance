"""Shared by the tests: the corpus, the checkout and its tools."""

import contextlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from settlement_evidence import corpus  # noqa: E402

CORPUS_DIR = ROOT / "corpus"
CORPUS = corpus.load(CORPUS_DIR)
NODE = shutil.which("node")
NODE_COMMAND = [NODE or "node", str(ROOT / "implementations" / "node" / "evaluate.mjs")]


def case(case_id: str) -> corpus.Case:
    return next(case for case in CORPUS.cases if case.id == case_id)


@contextlib.contextmanager
def tools_on_path():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        yield
    finally:
        sys.path.remove(str(ROOT / "tools"))
