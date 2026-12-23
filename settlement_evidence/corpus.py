"""Find, load and check the fixture corpus."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .contracts import CONTRACTS, Contract
from .core import decode

MANIFEST_SCHEMA = "conformance-manifest/v1"


class CorpusError(RuntimeError):
    """The corpus on disk is missing, incomplete or changed."""


@dataclass(frozen=True)
class Case:
    id: str
    contract: Contract
    title: dict[str, str]
    story: dict[str, str]
    input: str
    raw: bytes
    expected: dict[str, Any] | None  # None: the input must be rejected
    label: dict[str, Any]

    @property
    def must_be_rejected(self) -> bool:
        return self.expected is None

    @property
    def doc(self) -> Any:
        return decode(self.raw)


@dataclass(frozen=True)
class Corpus:
    version: str
    cases_sha256: str
    cases: tuple[Case, ...]

    def of(self, contract: Contract, rejected: bool = False) -> list[Case]:
        return [c for c in self.cases if c.contract is contract and c.must_be_rejected is rejected]


def default_root() -> Path:
    """The corpus of an installed package, or the one next to it in a source checkout."""
    package = Path(__file__).resolve().parent
    for candidate in (package / "_corpus", package.parent / "corpus"):
        if (candidate / "manifest.json").is_file():
            return candidate
    raise CorpusError("corpus not found; pass --corpus with the folder that holds manifest.json")


def load(root: Path | None = None) -> Corpus:
    """Read every case and refuse the corpus if a file no longer matches its recorded hash."""
    root = root or default_root()
    try:
        manifest = decode((root / "manifest.json").read_bytes())
        if manifest["schema"] != MANIFEST_SCHEMA:
            raise CorpusError("unknown manifest schema")
        cases = tuple(_case(root, entry) for entry in manifest["cases"])
        return Corpus(manifest["corpus_version"], manifest["cases_sha256"], cases)
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise CorpusError(f"corpus cannot be read: {error}") from error


def _case(root: Path, entry: dict[str, Any]) -> Case:
    raw = _checked(root, entry["input"], entry["input_sha256"])
    expected = None
    if entry["kind"] == "report":
        expected = decode(_checked(root, entry["expected"], entry["expected_sha256"]))
    return Case(
        id=entry["id"],
        contract=CONTRACTS[entry["contract"]],
        title=entry["title"],
        story=entry.get("story", {}),
        input=entry["input"],
        raw=raw,
        expected=expected,
        label=entry.get("label", {}),
    )


def _checked(root: Path, name: str, sha256: str) -> bytes:
    raw = (root / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise CorpusError(f"{name} differs from the manifest")
    return raw
