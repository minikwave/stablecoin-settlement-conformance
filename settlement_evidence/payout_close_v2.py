"""Payout-close contract v2: several receipts, split payouts and batch attribution.

docs/PAYOUT_CLOSE_V2.md is the normative text. The step numbers below are the ones used there.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from .core import InputError, ident, money, rows, shape, unit

INPUT_SCHEMA = "payout-close-fixture/v2"
REPORT_SCHEMA = "payout-close-report/v2"

MAX_RECEIPTS = 100
MAX_OBSERVATIONS = 500
MAX_ROWS = 10_000

_NETWORK = re.compile(r"[a-z0-9][a-z0-9-]{0,118}-fixture")
_SIGN = {"charge": 1, "refund": -1, "fee": -1}
_STATES = ("confirmed", "pending")

# What each reason does to the verdict. corpus/reason-codes.json carries the wording.
EFFECTS = {
    "ASSET_OR_SCALE_MISMATCH": "block",
    "CONFLICTING_RECORD": "block",
    "MERCHANT_ALLOCATION_MISMATCH": "block",
    "NEGATIVE_EXPECTED_AMOUNT": "block",
    "NETWORK_REF_MISMATCH": "block",
    "RECEIPT_OBSERVATION_CONFLICT": "block",
    "RECEIPT_OVER_ALLOCATED": "block",
    "UNKNOWN_MERCHANT": "block",
    "UNKNOWN_RECEIPT": "block",
    "EMPTY_BATCH": "inconclusive",
    "MISSING_INDEPENDENT_OBSERVATION": "inconclusive",
    "MISSING_MERCHANT_ALLOCATION": "inconclusive",
    "MISSING_SOURCE_ID": "inconclusive",
    "RECEIPT_NOT_CONFIRMED": "inconclusive",
    "RECEIPT_NOT_FULLY_ALLOCATED": "inconclusive",
    "EXACT_DUPLICATE_IGNORED": "info",
}

Row = dict[str, Any]


class _Findings:
    """Collects (code, subject, ref) once each and derives the verdict from them."""

    def __init__(self) -> None:
        self._items: set[tuple[str, str, str]] = set()
        self.duplicates = 0

    def add(self, code: str, subject: str, ref: str) -> None:
        self._items.add((code, subject, ref))

    def codes(self) -> list[str]:
        return sorted({code for code, _, _ in self._items})

    def verdict(self) -> str:
        effects = {EFFECTS[code] for code in self.codes()}
        if "block" in effects:
            return "BLOCK"
        return "INCONCLUSIVE" if "inconclusive" in effects else "FIXTURE_MATCH"

    def as_list(self) -> list[dict[str, str]]:
        return [{"code": c, "subject": s, "ref": r} for c, s, r in sorted(self._items)]


def compare_close_v2(doc: Any) -> dict[str, Any]:
    _validate(doc)
    close = doc["close"]
    batch, close_unit = close["batch_ref"], _unit(close)
    found = _Findings()

    receipts, receipts_dropped = _resolve_receipts(doc["receipts"], found)
    ledger, ledger_dropped = _resolve_rows(doc["ledger"], "ledger", batch, close_unit, found)
    payouts, payouts_dropped = _resolve_rows(doc["payouts"], "payout", batch, close_unit, found)

    # Step 3: merchants.
    expected: dict[str, int] = dict.fromkeys(
        sorted({row["merchant_ref"] for row in ledger + ledger_dropped}), 0
    )
    if not expected:
        found.add("EMPTY_BATCH", "ledger", batch)
    for row in ledger:
        expected[row["merchant_ref"]] += _SIGN[row["kind"]] * int(row["amount_minor"])
    paid = _sum_by(payouts, "merchant_ref")
    expected_unknown = {row["merchant_ref"] for row in ledger_dropped}
    paid_unknown = {row["merchant_ref"] for row in payouts_dropped}

    merchants = []
    for ref, net in expected.items():
        owed = None if ref in expected_unknown else net
        got = None if ref in paid_unknown else paid.get(ref, 0)
        if owed is not None and owed < 0:
            found.add("NEGATIVE_EXPECTED_AMOUNT", "merchant", ref)
        elif owed is not None and got is not None and owed != got:
            has_row = ref in paid
            code = "MERCHANT_ALLOCATION_MISMATCH" if has_row else "MISSING_MERCHANT_ALLOCATION"
            found.add(code, "merchant", ref)
        merchants.append(
            {
                "merchant_ref": ref,
                "expected_minor": _text(owed),
                "allocated_minor": _text(got),
                "difference_minor": _text(_minus(owed, got)),
            }
        )

    listed_receipts = {row["receipt_ref"] for row in doc["receipts"]}
    for row in payouts:
        if row["merchant_ref"] not in expected:
            found.add("UNKNOWN_MERCHANT", "payout", row["source_id"])
        if row["receipt_ref"] not in listed_receipts:
            found.add("UNKNOWN_RECEIPT", "payout", row["source_id"])

    # Step 4: receipts.
    cited = _sum_by(payouts, "receipt_ref")
    cited_unknown = {row["receipt_ref"] for row in payouts_dropped}
    receipt_total: int | None = None if receipts_dropped else 0
    receipt_reports = []
    for ref, receipt in receipts.items():
        amount: int | None = int(receipt["amount_minor"])
        if _unit(receipt) != close_unit:
            found.add("ASSET_OR_SCALE_MISMATCH", "receipt", ref)
            amount = None
        if receipt["network_ref"] != close["network_ref"]:
            found.add("NETWORK_REF_MISMATCH", "receipt", ref)
        allocated = None if ref in cited_unknown else cited.get(ref, 0)
        unallocated = _minus(amount, allocated)
        if unallocated is not None and unallocated < 0:
            found.add("RECEIPT_OVER_ALLOCATED", "receipt", ref)
        elif unallocated is not None and unallocated > 0:
            found.add("RECEIPT_NOT_FULLY_ALLOCATED", "receipt", ref)
        receipt_total = None if receipt_total is None or amount is None else receipt_total + amount
        receipt_reports.append(
            {
                "receipt_ref": ref,
                "amount_minor": _text(amount),
                "allocated_minor": _text(allocated),
                "unallocated_minor": _text(unallocated),
                "observation": _observe(receipt, doc["observations"], close["operator_ref"], found),
            }
        )

    # Step 5: the total-only check.
    expected_total = None if expected_unknown else sum(expected.values())
    if receipt_total is None or expected_total is None:
        total_only = "NOT_COMPARABLE"
    else:
        total_only = "MATCH" if receipt_total == expected_total else "MISMATCH"

    return {
        "schema": REPORT_SCHEMA,
        "case_id": doc["case_id"],
        "batch_ref": batch,
        "asset": close["asset"],
        "scale": close["scale"],
        "merchant_aware_check": found.verdict(),
        "total_only_check": total_only,
        "reason_codes": found.codes(),
        "findings": found.as_list(),
        "merchants": merchants,
        "receipts": receipt_reports,
        "receipt_total_minor": _text(receipt_total),
        "expected_total_minor": _text(expected_total),
        "exact_duplicates_ignored": found.duplicates,
        "receipt_authentication": "NOT_PERFORMED",
        "production_authorization": False,
    }


# --- step 1 and 2: identities and units --------------------------------------------------


def _resolve_receipts(receipts: list[Row], found: _Findings) -> tuple[dict[str, Row], bool]:
    """Return the usable receipts by reference, and whether any had to be dropped."""
    kept: dict[str, Row] = {}
    dropped = False
    for ref, group in sorted(_group_by(receipts, "receipt_ref").items()):
        if _is_consistent(group, "receipt", ref, found):
            kept[ref] = group[0]
        else:
            dropped = True
    return kept, dropped


def _resolve_rows(
    source: list[Row], subject: str, batch: str, close_unit: tuple[str, int], found: _Findings
) -> tuple[list[Row], list[Row]]:
    """Split the in-batch rows into those that can be added up and those that cannot."""
    kept: list[Row] = []
    dropped: list[Row] = []
    for source_id, group in _group_by(source, "source_id").items():
        in_batch = [row for row in group if row["batch_ref"] == batch]
        if not in_batch:
            continue
        if source_id is None:
            for row in in_batch:
                found.add("MISSING_SOURCE_ID", subject, row["merchant_ref"])
            dropped += in_batch
        elif not _is_consistent(group, subject, source_id, found):
            dropped += in_batch
        elif _unit(group[0]) != close_unit:
            found.add("ASSET_OR_SCALE_MISMATCH", subject, source_id)
            dropped.append(group[0])
        else:
            kept.append(group[0])
    return kept, dropped


def _is_consistent(group: list[Row], subject: str, ref: str, found: _Findings) -> bool:
    if any(row != group[0] for row in group[1:]):
        found.add("CONFLICTING_RECORD", subject, ref)
        return False
    if len(group) > 1:
        found.add("EXACT_DUPLICATE_IGNORED", subject, ref)
        found.duplicates += len(group) - 1
    return True


# --- step 4: what an independent observer saw ----------------------------------------------


def _observe(receipt: Row, observations: list[Row], operator: str, found: _Findings) -> str:
    ref = receipt["receipt_ref"]
    seen = [
        row for row in observations if row["receipt_ref"] == ref and row["observer_ref"] != operator
    ]
    if not seen:
        found.add("MISSING_INDEPENDENT_OBSERVATION", "receipt", ref)
        return "MISSING"
    facts = ("network_ref", "asset", "scale", "amount_minor")
    if any(row[key] != receipt[key] for row in seen for key in facts):
        found.add("RECEIPT_OBSERVATION_CONFLICT", "receipt", ref)
        return "CONFLICT"
    if any(row["state"] == "confirmed" for row in seen):
        return "CONFIRMED"
    found.add("RECEIPT_NOT_CONFIRMED", "receipt", ref)
    return "PENDING"


# --- input rules -----------------------------------------------------------------------------


def _validate(doc: Any) -> None:
    shape(
        doc,
        {
            "schema",
            "synthetic",
            "case_id",
            "close",
            "receipts",
            "observations",
            "ledger",
            "payouts",
        },
    )
    if doc["schema"] != INPUT_SCHEMA or doc["synthetic"] is not True:
        raise InputError("synthetic close fixture required")
    ident(doc["case_id"])

    close = doc["close"]
    shape(close, {"batch_ref", "operator_ref", "network_ref", "asset", "scale"})
    ident(close["batch_ref"])
    ident(close["operator_ref"])
    _network(close["network_ref"])
    unit(close["asset"], close["scale"])

    amount_keys = {"asset", "scale", "amount_minor"}
    for row in rows(doc["receipts"], "receipts", 1, MAX_RECEIPTS):
        shape(row, {"receipt_ref", "network_ref"} | amount_keys)
        ident(row["receipt_ref"])
        _network(row["network_ref"])
        _money(row)
    for row in rows(doc["observations"], "observations", 0, MAX_OBSERVATIONS):
        shape(row, {"observer_ref", "receipt_ref", "network_ref", "state"} | amount_keys)
        ident(row["observer_ref"])
        ident(row["receipt_ref"])
        _network(row["network_ref"])
        _choice(row["state"], _STATES)
        _money(row)
    for row in rows(doc["ledger"], "ledger", 1, MAX_ROWS):
        shape(row, {"source_id", "merchant_ref", "batch_ref", "kind"} | amount_keys)
        ident(row["source_id"], nullable=True)
        ident(row["merchant_ref"])
        ident(row["batch_ref"])
        _choice(row["kind"], _SIGN)
        _money(row)
    for row in rows(doc["payouts"], "payouts", 0, MAX_ROWS):
        shape(row, {"source_id", "merchant_ref", "batch_ref", "receipt_ref"} | amount_keys)
        ident(row["source_id"], nullable=True)
        ident(row["merchant_ref"])
        ident(row["batch_ref"])
        ident(row["receipt_ref"])
        _money(row)


def _network(value: Any) -> None:
    if not isinstance(value, str) or not _NETWORK.fullmatch(value):
        raise InputError("fixture network names only")


def _choice(value: Any, allowed: Iterable[str]) -> None:
    if not isinstance(value, str) or value not in allowed:
        raise InputError("unknown kind or state")


def _money(row: Row) -> None:
    money(row["asset"], row["scale"], row["amount_minor"])


# --- small helpers -----------------------------------------------------------------------------


def _unit(row: Row) -> tuple[str, int]:
    return row["asset"], row["scale"]


def _group_by(source: list[Row], key: str) -> dict[Any, list[Row]]:
    groups: dict[Any, list[Row]] = defaultdict(list)
    for row in source:
        groups[row[key]].append(row)
    return groups


def _sum_by(source: list[Row], key: str) -> dict[str, int]:
    totals: dict[str, int] = defaultdict(int)
    for row in source:
        totals[row[key]] += int(row["amount_minor"])
    return dict(totals)


def _minus(left: int | None, right: int | None) -> int | None:
    return None if left is None or right is None else left - right


def _text(amount: int | None) -> str | None:
    return None if amount is None else str(amount)
