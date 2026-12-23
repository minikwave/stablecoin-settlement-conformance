"""Does the corpus notice typical mistakes? Plant them one by one and see which cases object.

    python tools/mutation_check.py

Each mistake is a small edit of the v2 oracle. If the corpus still passes with a mistake in place,
a third-party implementation could make it too and pass, so the corpus needs another case. Exit
code 1 if any mistake goes unnoticed.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from settlement_evidence import corpus
from settlement_evidence.contracts import CLOSE_V2, core_fields
from settlement_evidence.core import InputError, same_report

SOURCE = ROOT / "settlement_evidence" / "payout_close_v2.py"

# mistake: (text in the oracle, what a mistaken implementation does instead)
MISTAKES = {
    "adds rows of other batches": (
        'in_batch = [row for row in group if row["batch_ref"] == batch]',
        "in_batch = group",
    ),
    "looks for repeats and conflicts inside the batch only": (
        "        if not in_batch:\n            continue\n",
        "        if not in_batch:\n            continue\n        group = in_batch\n",
    ),
    "counts repeated rows twice": (
        "        else:\n            kept.append(group[0])",
        "        else:\n            kept.extend(group)",
    ),
    "keeps the first of two contradicting rows": (
        'found.add("CONFLICTING_RECORD", subject, ref)\n        return False',
        "return True",
    ),
    "treats a repeated row as a conflict": (
        "if any(row != group[0] for row in group[1:]):",
        "if len(group) > 1:",
    ),
    "counts rows without an ID": ("if source_id is None:", "if False:"),
    "reports a row without an ID but still adds it": (
        'found.add("MISSING_SOURCE_ID", subject, row["merchant_ref"])\n            dropped += in_batch',
        'found.add("MISSING_SOURCE_ID", subject, row["merchant_ref"])\n            kept += in_batch',
    ),
    "adds amounts of another asset or scale": (
        "elif _unit(group[0]) != close_unit:",
        "elif False:",
    ),
    "compares the asset but not the scale": (
        'return row["asset"], row["scale"]',
        'return row["asset"], 0',
    ),
    "ignores the unit of the receipt": ("if _unit(receipt) != close_unit:", "if False:"),
    "forgets fees": ('"fee": -1}', '"fee": 0}'),
    "adds refunds instead of deducting them": ('"refund": -1', '"refund": 1'),
    "adds amounts in floating point": (
        'totals[row[key]] += int(row["amount_minor"])',
        'totals[row[key]] = int(totals[row[key]] + float(row["amount_minor"]))',
    ),
    "never compares merchants": (
        "elif owed is not None and got is not None and owed != got:",
        "elif False:",
    ),
    "accepts a merchant who is overpaid": (
        "elif owed is not None and got is not None and owed != got:",
        "elif owed is not None and got is not None and owed > got:",
    ),
    "calls a merchant without a payout row paid": (
        'code = "MERCHANT_ALLOCATION_MISMATCH" if has_row else "MISSING_MERCHANT_ALLOCATION"\n'
        '            found.add(code, "merchant", ref)',
        'if has_row:\n                found.add("MERCHANT_ALLOCATION_MISMATCH", "merchant", ref)',
    ),
    "calls missing evidence a contradiction": (
        '"MISSING_MERCHANT_ALLOCATION": "inconclusive"',
        '"MISSING_MERCHANT_ALLOCATION": "block"',
    ),
    "wants a payout row for a merchant owed nothing": (
        "elif owed is not None and got is not None and owed != got:",
        "elif owed is not None and got is not None and (owed != got or ref not in paid):",
    ),
    "lets a negative balance pass": (
        'found.add("NEGATIVE_EXPECTED_AMOUNT", "merchant", ref)',
        "pass",
    ),
    "ignores payouts to unknown merchants": (
        'found.add("UNKNOWN_MERCHANT", "payout", row["source_id"])',
        "pass",
    ),
    "ignores payouts that cite an unlisted receipt": (
        'found.add("UNKNOWN_RECEIPT", "payout", row["source_id"])',
        "pass",
    ),
    "ignores the network": ('found.add("NETWORK_REF_MISMATCH", "receipt", ref)', "pass"),
    "lets payouts exceed the receipt": (
        'found.add("RECEIPT_OVER_ALLOCATED", "receipt", ref)',
        "pass",
    ),
    "ignores an unexplained remainder": (
        'found.add("RECEIPT_NOT_FULLY_ALLOCATED", "receipt", ref)',
        "pass",
    ),
    "does not need an observation": (
        'found.add("MISSING_INDEPENDENT_OBSERVATION", "receipt", ref)',
        "pass",
    ),
    "lets the operator confirm its own receipt": (
        'if row["receipt_ref"] == ref and row["observer_ref"] != operator',
        'if row["receipt_ref"] == ref',
    ),
    "treats pending as confirmed": (
        'found.add("RECEIPT_NOT_CONFIRMED", "receipt", ref)\n    return "PENDING"',
        'return "CONFIRMED"',
    ),
    "wants every observer to have confirmed": (
        'if any(row["state"] == "confirmed" for row in seen):',
        'if all(row["state"] == "confirmed" for row in seen):',
    ),
    "is satisfied when one of several observers agrees": (
        "if any(row[key] != receipt[key] for row in seen for key in facts):",
        "if all(any(row[key] != receipt[key] for key in facts) for row in seen):",
    ),
    "compares only the observed amount": (
        'facts = ("network_ref", "asset", "scale", "amount_minor")',
        'facts = ("amount_minor",)',
    ),
    "mixes up observations of different receipts": (
        'if row["receipt_ref"] == ref and row["observer_ref"] != operator',
        'if row["observer_ref"] != operator',
    ),
    "passes an empty batch": ('found.add("EMPTY_BATCH", "ledger", batch)', "pass"),
    "lets a missing row outrank a contradiction": (
        'if "block" in effects:\n            return "BLOCK"\n'
        '        return "INCONCLUSIVE" if "inconclusive" in effects else "FIXTURE_MATCH"',
        'if "inconclusive" in effects:\n            return "INCONCLUSIVE"\n'
        '        return "BLOCK" if "block" in effects else "FIXTURE_MATCH"',
    ),
    "calls a merchant unknown when its only sale was unusable": (
        "for row in ledger + ledger_dropped})",
        "for row in ledger})",
    ),
    "compares totals that a dropped payout made incomplete": (
        'paid_unknown = {row["merchant_ref"] for row in payouts_dropped}',
        "paid_unknown = set()",
    ),
    "compares a receipt that a dropped payout made incomplete": (
        'cited_unknown = {row["receipt_ref"] for row in payouts_dropped}',
        "cited_unknown = set()",
    ),
}


def mistaken(old: str, new: str) -> types.ModuleType:
    source = SOURCE.read_text("utf-8")
    if source.count(old) != 1:
        raise SystemExit(f"the oracle changed, update this mistake:\n{old}")
    module = types.ModuleType("settlement_evidence.mistaken")
    module.__package__ = "settlement_evidence"
    exec(compile(source.replace(old, new), "mistaken", "exec"), module.__dict__)
    return module


def objections(module: types.ModuleType, cases: list[corpus.Case]) -> tuple[list[str], list[str]]:
    """Cases whose verdict, reasons or amounts differ, and those where any other field does."""
    in_core, elsewhere = [], []
    for case in cases:
        try:
            report = module.compare_close_v2(case.doc)
        except (InputError, KeyError, ValueError):
            in_core.append(case.id)
            continue
        if core_fields(CLOSE_V2, report) != core_fields(CLOSE_V2, case.expected):
            in_core.append(case.id)
        elif not same_report(report, case.expected):
            elsewhere.append(case.id)
    return in_core, elsewhere


def main() -> int:
    cases = corpus.load(ROOT / "corpus").of(CLOSE_V2)
    unnoticed = 0
    for name, (old, new) in MISTAKES.items():
        in_core, elsewhere = objections(mistaken(old, new), cases)
        first = (in_core or elsewhere or ["NOT NOTICED"])[0].removeprefix("payout-close-v2/")
        level = "" if in_core or not elsewhere else "  (full report only)"
        unnoticed += not in_core
        print(f"{len(in_core):>3}  {name:<58} {first}{level}")
    print(f"\n{len(MISTAKES) - unnoticed} of {len(MISTAKES)} mistakes change a core result")
    return 1 if unnoticed else 0


if __name__ == "__main__":
    raise SystemExit(main())
