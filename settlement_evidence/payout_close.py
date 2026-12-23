"""Payout-close contract v1: one omnibus receipt, one evidence row per merchant.

The rules are written out in docs/PAYOUT_CLOSE_V1.md. This version is frozen: new behaviour
goes into a new contract version, so a published result never changes meaning.
"""

from __future__ import annotations

from typing import Any

from .core import InputError, display, ident, money, rows, shape

INPUT_SCHEMA = "payout-close-fixture/v1"
REPORT_SCHEMA = "payout-close-report/v1"
NETWORK_HINT = "paychain-testnet-fixture"
MAX_MERCHANTS = 1_000


def compare_close(doc: Any) -> dict[str, Any]:
    shape(doc, {"schema", "synthetic", "case_id", "receipt", "merchant_ledger", "allocation"})
    if doc["schema"] != INPUT_SCHEMA or doc["synthetic"] is not True:
        raise InputError("synthetic close fixture required")
    ident(doc["case_id"])

    receipt = doc["receipt"]
    shape(receipt, {"fixture_ref", "network_hint", "asset", "scale", "amount_minor"})
    ident(receipt["fixture_ref"])
    if receipt["network_hint"] != NETWORK_HINT:
        raise InputError("fixture network hint only")
    asset, scale = receipt["asset"], receipt["scale"]
    money(asset, scale, receipt["amount_minor"])

    reasons: set[str] = set()
    expected: dict[str, int] = {}
    for row in rows(doc["merchant_ledger"], "merchant_ledger", 1, MAX_MERCHANTS):
        shape(row, {"merchant_ref", "gross_minor", "prior_refund_minor"})
        ident(row["merchant_ref"])
        money(asset, scale, row["gross_minor"])
        money(asset, scale, row["prior_refund_minor"])
        if row["merchant_ref"] in expected:
            raise InputError("duplicate merchant ledger row")
        net = int(row["gross_minor"]) - int(row["prior_refund_minor"])
        expected[row["merchant_ref"]] = net
        if net < 0:
            reasons.add("NEGATIVE_EXPECTED_AMOUNT")

    allocated: dict[str, int] = {}
    if doc["allocation"] is not None:
        for row in rows(doc["allocation"], "allocation", 0, MAX_MERCHANTS):
            shape(row, {"merchant_ref", "receipt_ref", "amount_minor"})
            ident(row["merchant_ref"])
            ident(row["receipt_ref"])
            money(asset, scale, row["amount_minor"])
            if row["merchant_ref"] in allocated:
                raise InputError("duplicate merchant allocation row")
            if row["receipt_ref"] != receipt["fixture_ref"]:
                reasons.add("ALLOCATION_RECEIPT_MISMATCH")
            allocated[row["merchant_ref"]] = int(row["amount_minor"])

    receipt_total = int(receipt["amount_minor"])
    expected_total = sum(expected.values())
    if expected_total != receipt_total:
        reasons.add("OMNIBUS_TOTAL_MISMATCH")
    if set(allocated) - set(expected):
        reasons.add("UNKNOWN_MERCHANT")
    if doc["allocation"] is not None and sum(allocated.values()) != receipt_total:
        reasons.add("ALLOCATION_TOTAL_MISMATCH")
    if any(allocated.get(ref, net) != net for ref, net in expected.items()):
        reasons.add("MERCHANT_ALLOCATION_MISMATCH")

    missing = set(expected) - set(allocated)
    verdict = "BLOCK" if reasons else "INCONCLUSIVE" if missing else "FIXTURE_MATCH"
    if missing:
        reasons.add("MISSING_MERCHANT_ALLOCATION")

    return {
        "schema": REPORT_SCHEMA,
        "case_id": doc["case_id"],
        "asset": asset,
        "scale": scale,
        "receipt_fixture_ref": receipt["fixture_ref"],
        "receipt_amount_display": display(receipt_total, scale),
        "total_only_check": "MATCH" if expected_total == receipt_total else "MISMATCH",
        "merchant_aware_check": verdict,
        "reason_codes": sorted(reasons),
        "merchants": [
            {
                "merchant_ref": ref,
                "expected_minor": str(expected[ref]),
                "allocated_minor": str(allocated[ref]) if ref in allocated else None,
            }
            for ref in sorted(expected)
        ],
        "receipt_authentication": "NOT_PERFORMED",
        "production_authorization": False,
    }
