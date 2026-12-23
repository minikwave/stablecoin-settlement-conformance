"""Write the generated part of corpus/, or check that it is up to date.

    python tools/build_corpus.py          write the files
    python tools/build_corpus.py --check  change nothing, exit 1 if a file would change

The v0.3 inputs are read, never written. Expected reports come from the reference oracle. The
labels are written separately to keep the oracle honest. They go into the manifest, and the tests
compare them with the reports.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import cases_rejected
from cases_v1 import CLOSE_V1_CASES, ORDER_CASES
from cases_v2 import CASES
from settlement_evidence import __version__
from settlement_evidence.contracts import evaluate
from settlement_evidence.core import decode, digest

CORPUS = ROOT / "corpus"
ORDER, CLOSE_V1, CLOSE_V2 = (
    "settlement-evidence/v1",
    "payout-close-fixture/v1",
    "payout-close-fixture/v2",
)


def one_row_per_line(doc: dict[str, Any]) -> str:
    """Readable JSON: every record on its own line, so a diff shows the row that changed."""
    lines = []
    for key, value in doc.items():
        if isinstance(value, list) and value:
            inner = ",\n".join("    " + json.dumps(row) for row in value)
            lines.append(f"  {json.dumps(key)}: [\n{inner}\n  ]")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value)}")
    return "{\n" + ",\n".join(lines) + "\n}\n"


def report_text(doc: Any) -> str:
    return json.dumps(evaluate(doc), sort_keys=True, indent=2) + "\n"


class Builder:
    def __init__(self) -> None:
        self.files: dict[Path, str] = {}
        self.cases: list[dict[str, Any]] = []

    def report_case(
        self,
        folder: str,
        name: str,
        contract: str,
        title: tuple[str, str],
        story: tuple[str, str],
        label: dict[str, Any],
        raw: bytes,
    ) -> None:
        source, expected = f"inputs/{folder}/{name}.json", f"expected/{folder}/{name}.json"
        text = report_text(decode(raw))
        self.files[CORPUS / expected] = text
        self.cases.append(
            {
                "id": f"{folder}/{name}",
                "contract": contract,
                "kind": "report",
                "title": {"en": title[0], "ko": title[1]},
                "story": {"en": story[0], "ko": story[1]},
                "input": source,
                "input_sha256": hashlib.sha256(raw).hexdigest(),
                "expected": expected,
                "expected_sha256": hashlib.sha256(text.encode()).hexdigest(),
                "label": label,
            }
        )

    def reject_case(
        self, folder: str, name: str, contract: str, title: tuple[str, str], doc: dict[str, Any]
    ) -> None:
        source = f"inputs/rejected/{folder}/{name}.json"
        text = one_row_per_line(doc)
        self.files[CORPUS / source] = text
        self.cases.append(
            {
                "id": f"rejected/{folder}/{name}",
                "contract": contract,
                "kind": "reject",
                "title": {"en": title[0], "ko": title[1]},
                "input": source,
                "input_sha256": hashlib.sha256(text.encode()).hexdigest(),
            }
        )


def build() -> dict[Path, str]:
    out = Builder()

    for name, case in ORDER_CASES.items():
        raw = (CORPUS / "inputs" / "order-v1" / f"{name}.json").read_bytes()
        orders = {
            ref: {"reasons": list(reasons), "expected_minor": owed, "observed_minor": paid}
            for ref, (reasons, owed, paid) in case["orders"].items()
        }
        label = {"verdict": case["verdict"], "orders": orders}
        out.report_case("order-v1", name, ORDER, case["title"], case["story"], label, raw)

    for name, case in CLOSE_V1_CASES.items():
        raw = (CORPUS / "inputs" / "payout-close-v1" / f"{name}.json").read_bytes()
        label = _close_label(
            case["verdict"], case["reason_codes"], case["total_only"], case["merchants"]
        )
        out.report_case("payout-close-v1", name, CLOSE_V1, case["title"], case["story"], label, raw)

    for case in CASES:
        text = one_row_per_line(case.document())
        out.files[CORPUS / "inputs" / "payout-close-v2" / f"{case.name}.json"] = text
        label = _close_label(case.verdict, case.codes, case.total_only, case.merchants)
        out.report_case(
            "payout-close-v2", case.name, CLOSE_V2, case.title, case.story, label, text.encode()
        )

    order_doc = _load("order-v1/partial-refund-gap")
    close_v1_doc = _load("payout-close-v1/correct")
    for folder, contract, changes, valid in (
        ("order-v1", ORDER, cases_rejected.ORDER_V1, order_doc),
        ("payout-close-v1", CLOSE_V1, cases_rejected.CLOSE_V1, close_v1_doc),
        ("payout-close-v2", CLOSE_V2, cases_rejected.CLOSE_V2, cases_rejected.valid_v2_document()),
    ):
        for name, (title_en, title_ko, change) in changes.items():
            doc = copy.deepcopy(valid)
            change(doc)
            out.reject_case(folder, name, contract, (title_en, title_ko), doc)

    manifest = {
        "schema": "conformance-manifest/v1",
        "corpus_version": __version__,
        "synthetic": True,
        "cases_sha256": digest(
            [[c["id"], c["input_sha256"], c.get("expected_sha256")] for c in out.cases]
        ),
        "cases": out.cases,
    }
    out.files[CORPUS / "manifest.json"] = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    return out.files


def _load(name: str) -> dict[str, Any]:
    return decode((CORPUS / "inputs" / f"{name}.json").read_bytes())


def _close_label(
    verdict: str,
    codes: tuple[str, ...],
    total_only: str,
    merchants: dict[str, tuple[str | None, str | None]],
) -> dict[str, Any]:
    return {
        "verdict": verdict,
        "reason_codes": list(codes),
        "total_only_check": total_only,
        "merchants": {
            ref: {"expected_minor": owed, "allocated_minor": paid}
            for ref, (owed, paid) in merchants.items()
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="report stale files, write nothing")
    options = parser.parse_args()

    files = build()
    stale = [
        path for path, text in files.items() if not path.exists() or path.read_text("utf-8") != text
    ]
    generated = {p for p in files if p.suffix == ".json"}
    kept = {CORPUS / "inputs" / c["input"].removeprefix("inputs/") for c in _manifest_cases(files)}
    on_disk = {p for folder in ("inputs", "expected") for p in (CORPUS / folder).rglob("*.json")}
    orphans = sorted(on_disk - generated - kept)

    for path in orphans:
        print(f"not in the manifest: {path.relative_to(ROOT)}")
    if options.check:
        for path in stale:
            print(f"out of date: {path.relative_to(ROOT)}")
        return 1 if stale or orphans else 0
    for path in stale:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(files[path], "utf-8", newline="\n")
    print(f"{len(files)} files, {len(stale)} written")
    return 1 if orphans else 0


def _manifest_cases(files: dict[Path, str]) -> list[dict[str, Any]]:
    return json.loads(files[CORPUS / "manifest.json"])["cases"]


if __name__ == "__main__":
    raise SystemExit(main())
