"""The contracts this kit can evaluate, looked up by the schema name inside the input."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import core, payout_close, payout_close_v2
from .core import InputError

Report = dict[str, Any]


@dataclass(frozen=True)
class Contract:
    schema: str
    evaluate: Callable[[Any], Report]
    clean: str  # the one verdict that means "nothing stands in the way"
    row_lists: tuple[str, ...]  # lists whose order must never change the report


ORDER = Contract(core.ORDER_SCHEMA, core.reconcile, "ARITHMETIC_MATCH", ("orders", "records"))
CLOSE_V1 = Contract(
    payout_close.INPUT_SCHEMA,
    payout_close.compare_close,
    "FIXTURE_MATCH",
    ("merchant_ledger", "allocation"),
)
CLOSE_V2 = Contract(
    payout_close_v2.INPUT_SCHEMA,
    payout_close_v2.compare_close_v2,
    "FIXTURE_MATCH",
    ("receipts", "observations", "ledger", "payouts"),
)
CONTRACTS = {contract.schema: contract for contract in (ORDER, CLOSE_V1, CLOSE_V2)}

_ORDER_RANK = {"ARITHMETIC_MATCH": 0, "DIFFERENCE": 1, "REVIEW": 2}
_ORDER_CORE = (
    "order_id",
    "status",
    "reasons",
    "expected_minor",
    "observed_minor",
    "difference_minor",
)
_MERCHANT_CORE = ("merchant_ref", "expected_minor", "allocated_minor")


def contract_of(doc: Any) -> Contract:
    schema = doc.get("schema") if isinstance(doc, dict) else None
    if not isinstance(schema, str) or schema not in CONTRACTS:
        raise InputError("unsupported schema")
    return CONTRACTS[schema]


def evaluate(doc: Any) -> Report:
    """Run the reference oracle that belongs to the input's schema."""
    return contract_of(doc).evaluate(doc)


def verdict(contract: Contract, report: Any) -> str:
    """The one-word result of a report. For several orders, the worst status counts."""
    if contract is ORDER:
        statuses = [order["status"] for order in report["orders"]]
        return max(statuses, key=lambda status: _ORDER_RANK.get(status, len(_ORDER_RANK)))
    return report["merchant_aware_check"]


def core_fields(contract: Contract, report: Any) -> Any:
    """What two implementations must agree on even if they format their reports differently."""
    if contract is ORDER:
        orders = [{key: order[key] for key in _ORDER_CORE} for order in report["orders"]]
        for order in orders:
            order["reasons"] = sorted(order["reasons"])
        return sorted(orders, key=lambda order: order["order_id"])
    merchants = [{key: row[key] for key in _MERCHANT_CORE} for row in report["merchants"]]
    return {
        "verdict": report["merchant_aware_check"],
        "reason_codes": sorted(report["reason_codes"]),
        "merchants": sorted(merchants, key=lambda row: row["merchant_ref"]),
    }


def reordered(contract: Contract, doc: Any) -> Any | None:
    """The same records in reverse order, or None if there is nothing to reorder."""
    changed = {
        name: doc[name][::-1]
        for name in contract.row_lists
        if isinstance(doc[name], list) and doc[name][::-1] != doc[name]
    }
    return {**doc, **changed} if changed else None
