"""Order-level evidence comparison, plus the strict JSON helpers every contract shares.

Every function here is pure: no clock, no network, no file access. The result is an
arithmetic comparison of supplied records. It never authorizes a payment.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from typing import Any

ORDER_SCHEMA = "settlement-evidence/v1"

MAX_INPUT_BYTES = 2_000_000
MAX_ORDERS = 1_000
MAX_RECORDS = 10_000

_ID = re.compile(r"[A-Za-z0-9_.:/-]{1,128}")
_AMOUNT = re.compile(r"0|[1-9][0-9]{0,37}")
_ASSET = re.compile(r"[A-Z0-9]{2,12}")

# Each record kind may come from one source only, so a payout can never vouch for itself.
RECORD_SOURCES = {
    "charge": "order_ledger",
    "refund": "order_ledger",
    "fee": "order_ledger",
    "payout": "payout_statement",
    "receipt": "paychain_fixture",
    "anchor": "paychain_fixture",
}
_MONEY_KINDS = ("charge", "refund", "fee", "payout")

# Reasons that are worth reporting but do not hold an order back.
_HARMLESS_REASONS = {"NO_FIXTURE_RECEIPT", "EXACT_DUPLICATE_IGNORED"}


class InputError(ValueError):
    """The input does not follow its contract, so no report is produced."""


# --- strict JSON -----------------------------------------------------------------------


def canonical(value: Any) -> bytes:
    """Encode as sorted, compact ASCII JSON. Deterministic, but not full RFC 8785."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def _refuse_number(text: str) -> Any:
    raise InputError("numbers must be plain integers")


def decode(raw: bytes) -> Any:
    """Parse UTF-8 JSON. Refuses duplicate keys, non-integer numbers and oversized input."""
    if len(raw) > MAX_INPUT_BYTES:
        raise InputError("input too large")
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_float=_refuse_number,
            parse_constant=_refuse_number,
        )
    except InputError:
        raise
    except (ValueError, RecursionError):
        raise InputError("invalid JSON") from None


# --- field checks ----------------------------------------------------------------------


def shape(value: Any, keys: set[str]) -> None:
    if not isinstance(value, dict) or set(value) != keys:
        raise InputError("unexpected or missing fields")


def rows(value: Any, name: str, minimum: int, maximum: int) -> list[Any]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise InputError(f"{name}: expected {minimum} to {maximum} rows")
    return value


def ident(value: Any, nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise InputError("invalid ID")


def unit(asset: Any, scale: Any) -> None:
    if not isinstance(asset, str) or not _ASSET.fullmatch(asset):
        raise InputError("invalid asset")
    if type(scale) is not int or not 0 <= scale <= 18:
        raise InputError("invalid scale")


def money(asset: Any, scale: Any, amount: Any) -> None:
    unit(asset, scale)
    if not isinstance(amount, str) or not _AMOUNT.fullmatch(amount):
        raise InputError("invalid amount string")


def display(minor: int, scale: int) -> str:
    """Write an integer count of minor units as a decimal string, for people to read."""
    sign = "-" if minor < 0 else ""
    digits = str(abs(minor)).zfill(scale + 1)
    if scale == 0:
        return sign + digits
    return f"{sign}{digits[:-scale]}.{digits[-scale:]}"


# --- order-level comparison ------------------------------------------------------------


def _validate(doc: Any) -> None:
    shape(doc, {"schema", "synthetic", "orders", "records"})
    if doc["schema"] != ORDER_SCHEMA or type(doc["synthetic"]) is not bool:
        raise InputError("unsupported schema")
    for order in rows(doc["orders"], "orders", 1, MAX_ORDERS):
        shape(order, {"id", "asset", "scale"})
        ident(order["id"])
        unit(order["asset"], order["scale"])
    if len({order["id"] for order in doc["orders"]}) != len(doc["orders"]):
        raise InputError("duplicate order ID")
    for record in rows(doc["records"], "records", 0, MAX_RECORDS):
        shape(record, {"source", "id", "order_ref", "kind", "asset", "scale", "amount_minor"})
        ident(record["source"])
        ident(record["id"], nullable=True)
        ident(record["order_ref"], nullable=True)
        kind = record["kind"]
        if not isinstance(kind, str) or RECORD_SOURCES.get(kind) != record["source"]:
            raise InputError("kind and source do not belong together")
        if kind in _MONEY_KINDS:
            money(record["asset"], record["scale"], record["amount_minor"])
        elif any(record[field] is not None for field in ("asset", "scale", "amount_minor")):
            raise InputError("receipt and anchor records carry no amounts")


def reconcile(doc: Any) -> dict[str, Any]:
    """Compare each order's ledger records with its payout statement records."""
    _validate(doc)
    orders = sorted(doc["orders"], key=lambda order: order["id"])
    records = sorted(doc["records"], key=canonical)
    known = {order["id"] for order in orders}

    flags: dict[str, set[str]] = defaultdict(set)
    assigned: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_identity: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    unresolved: list[dict[str, Any]] = []
    duplicates = 0

    for record in records:
        ref = record["order_ref"]
        if ref not in known:
            unresolved.append(_unresolved(record["source"], record["id"], "UNMATCHED_ORDER_REF"))
        if record["id"] is None:
            if ref in known:
                flags[ref].add("MISSING_SOURCE_ID")
            unresolved.append(_unresolved(record["source"], None, "MISSING_SOURCE_ID"))
            continue
        by_identity[record["source"], record["id"]].append(record)

    for (source, source_id), group in sorted(by_identity.items()):
        first = group[0]
        if any(record != first for record in group[1:]):
            for record in group:
                if record["order_ref"] in known:
                    flags[record["order_ref"]].add("CONFLICTING_RECORD")
            unresolved.append(_unresolved(source, source_id, "CONFLICTING_RECORD"))
            continue
        ref = first["order_ref"]
        duplicates += len(group) - 1
        if ref in known:
            if len(group) > 1:
                flags[ref].add("EXACT_DUPLICATE_IGNORED")
            assigned[ref].append(first)

    report = {
        "schema": ORDER_SCHEMA + "/report",
        "synthetic": doc["synthetic"],
        "input_sha256": digest(
            {
                "schema": ORDER_SCHEMA,
                "synthetic": doc["synthetic"],
                "orders": orders,
                "records": records,
            }
        ),
        "canonicalization": "restricted deterministic JSON v1 (not RFC8785)",
        "exact_duplicates_ignored": duplicates,
        "unresolved_records": sorted(unresolved, key=canonical),
        "orders": [
            _order_report(order, assigned[order["id"]], flags[order["id"]], bool(unresolved))
            for order in orders
        ],
        "payment_authorization": False,
        "note": "Arithmetic comparison only; no source authentication or final settlement.",
    }
    report["report_sha256"] = digest(report)
    return report


def _unresolved(source: str, source_id: str | None, reason: str) -> dict[str, Any]:
    return {"source": source, "id": source_id, "reason": reason}


def _order_report(
    order: dict[str, Any], records: list[dict[str, Any]], reasons: set[str], unresolved: bool
) -> dict[str, Any]:
    asset, scale = order["asset"], order["scale"]
    sums = dict.fromkeys(_MONEY_KINDS, 0)
    counts = dict.fromkeys(_MONEY_KINDS, 0)
    present = {"receipt": False, "anchor": False}
    for record in records:
        kind = record["kind"]
        if kind in present:
            present[kind] = True
        elif (record["asset"], record["scale"]) != (asset, scale):
            reasons.add("ASSET_OR_SCALE_MISMATCH")
        else:
            sums[kind] += int(record["amount_minor"])
            counts[kind] += 1

    expected = sums["charge"] - sums["refund"] - sums["fee"]
    observed = sums["payout"]
    difference = expected - observed

    if counts["charge"] == 0:
        reasons.add("MISSING_CHARGE")
    elif counts["charge"] > 1:
        reasons.add("MULTIPLE_CHARGES")
    if expected < 0:
        reasons.add("ADJUSTMENTS_EXCEED_CHARGE")
    if not counts["payout"]:
        reasons.add("MISSING_PAYOUT_STATEMENT")
    if not present["receipt"]:
        reasons.add("NO_FIXTURE_RECEIPT")
        if present["anchor"]:
            reasons.add("ANCHOR_WITHOUT_RECEIPT")
    if unresolved:
        reasons.add("UNRESOLVED_INPUT_RECORDS")

    if reasons - _HARMLESS_REASONS:
        status = "REVIEW"
    elif difference:
        status = "DIFFERENCE"
        reasons.add("PAYOUT_DIFFERENCE")
    else:
        status = "ARITHMETIC_MATCH"

    return {
        "order_id": order["id"],
        "asset": asset,
        "scale": scale,
        "status": status,
        "expected_minor": str(expected),
        "observed_minor": str(observed),
        "difference_minor": str(difference),
        "expected_display": display(expected, scale),
        "observed_display": display(observed, scale),
        "difference_display": display(difference, scale),
        "components_minor": {kind: str(total) for kind, total in sums.items()},
        "reasons": sorted(reasons),
        "source_refs": sorted(
            ({"source": r["source"], "id": r["id"], "kind": r["kind"]} for r in records),
            key=canonical,
        ),
        "fixture_receipt_status": "PRESENT_UNVERIFIED" if present["receipt"] else "ABSENT",
        "fixture_anchor_status": "PRESENT_UNVERIFIED" if present["anchor"] else "ABSENT",
        "payout_status": "STATEMENT_PRESENT_UNVERIFIED" if counts["payout"] else "NO_STATEMENT",
        "finality": "NOT_ESTABLISHED",
    }


def same_report(actual: Any, supplied: Any) -> bool:
    """True when both encode to the same bytes. A value that cannot be encoded never matches."""
    try:
        return canonical(actual) == canonical(supplied)
    except (TypeError, ValueError, RecursionError):
        return False


def verify(doc: Any, report: Any) -> bool:
    """Recompute an order-level report from its input and compare it with the one supplied."""
    return same_report(reconcile(doc), report)
