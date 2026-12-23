"""Random inputs for all three contracts, used by the property tests and the cross-check.

Each input starts as a consistent story, in which every merchant is paid exactly, and then up to
three things go wrong in it. This produces all verdicts in useful numbers, which purely random rows
do not. The same seed always gives the same inputs.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from random import Random
from typing import Any

Doc = dict[str, Any]
Mutation = Callable[[Random, Doc], None]

NETWORK = "paychain-testnet-fixture"
UNITS = [("USDC", 6), ("JPY", 0), ("TEST18", 18)]
MONEY_LISTS = ("receipts", "observations", "ledger", "payouts")


# --- payout close v2 -----------------------------------------------------------------------------


def consistent_close(rng: Random) -> Doc:
    asset, scale = rng.choice(UNITS)
    size = rng.choice([10, 1_000, 10**9, 10**24])
    money = {"asset": asset, "scale": scale}
    ledger, owed = [], {}
    for name in "ABCD"[: rng.randint(1, 4)]:
        merchant = f"merchant-{name}"
        sales = [rng.randint(1, size) for _ in range(rng.randint(1, 3))]
        left = sum(sales)
        rows = [("charge", amount) for amount in sales]
        for kind in ("refund", "fee"):
            if left and rng.random() < 0.5:
                amount = left if rng.random() < 0.1 else rng.randint(0, left)
                rows.append((kind, amount))
                left -= amount
        for kind, amount in rows:
            ledger.append(
                {
                    "source_id": f"L{len(ledger)}",
                    "merchant_ref": merchant,
                    "batch_ref": "batch-02",
                    "kind": kind,
                    **money,
                    "amount_minor": str(amount),
                }
            )
        owed[merchant] = left

    payouts: list[Doc] = []
    funded: dict[str, int] = {f"R{number}": 0 for number in range(rng.randint(1, 3))}
    for merchant, amount in owed.items():
        left = amount
        while left > 0:
            part = left if len(payouts) > 8 or rng.random() < 0.6 else rng.randint(1, left)
            receipt = rng.choice(list(funded))
            payouts.append(
                {
                    "source_id": f"P{len(payouts)}",
                    "merchant_ref": merchant,
                    "batch_ref": "batch-02",
                    "receipt_ref": receipt,
                    **money,
                    "amount_minor": str(part),
                }
            )
            funded[receipt] += part
            left -= part

    receipts = [
        {"receipt_ref": ref, "network_ref": NETWORK, **money, "amount_minor": str(amount)}
        for ref, amount in funded.items()
    ]
    observations = [
        {**receipt, "observer_ref": rng.choice(["observer-1", "observer-2"]), "state": "confirmed"}
        for receipt in receipts
    ]
    return {
        "schema": "payout-close-fixture/v2",
        "synthetic": True,
        "case_id": "random",
        "close": {
            "batch_ref": "batch-02",
            "operator_ref": "operator",
            "network_ref": NETWORK,
            **money,
        },
        "receipts": receipts,
        "observations": observations,
        "ledger": ledger,
        "payouts": payouts,
    }


def _row(rng: Random, doc: Doc, *names: str) -> Doc | None:
    filled = [name for name in names if doc.get(name)]
    return rng.choice(doc[rng.choice(filled)]) if filled else None


def _set(key: str, values: list[Any], *names: str) -> Mutation:
    def mutate(rng: Random, doc: Doc) -> None:
        row = _row(rng, doc, *names)
        if row is not None:
            row[key] = rng.choice(values)

    return mutate


def _shift_amount(rng: Random, doc: Doc) -> None:
    row = _row(rng, doc, *MONEY_LISTS)
    if row is not None:
        row["amount_minor"] = str(max(0, int(row["amount_minor"]) + rng.choice([-1, 1, -10, 10])))


def _swap_merchants(rng: Random, doc: Doc) -> None:
    if len(doc["payouts"]) > 1:
        a, b = rng.sample(doc["payouts"], 2)
        a["merchant_ref"], b["merchant_ref"] = b["merchant_ref"], a["merchant_ref"]


def _drop(rng: Random, doc: Doc) -> None:
    name = rng.choice(MONEY_LISTS)
    if len(doc[name]) > (1 if name in ("receipts", "ledger") else 0):
        doc[name].pop(rng.randrange(len(doc[name])))


def _repeat(rng: Random, doc: Doc) -> None:
    name = rng.choice(MONEY_LISTS)
    if doc[name]:
        doc[name].insert(rng.randint(0, len(doc[name])), copy.deepcopy(rng.choice(doc[name])))


def _contradict(rng: Random, doc: Doc) -> None:
    _repeat(rng, doc)
    _shift_amount(rng, doc)


def _other_batch_repeat(rng: Random, doc: Doc) -> None:
    name = rng.choice(["ledger", "payouts"])
    if doc[name]:
        doc[name].append({**rng.choice(doc[name]), "batch_ref": "batch-01"})


def _unrelated_batch(rng: Random, doc: Doc) -> None:
    for name in ("ledger", "payouts"):
        if doc[name]:
            row = {**rng.choice(doc[name]), "batch_ref": "batch-01"}
            row["source_id"] = rng.choice([None, f"other-{rng.randint(1, 2)}"])
            doc[name].append(row)


def _pending_twin(rng: Random, doc: Doc) -> None:
    if doc["observations"]:
        doc["observations"].append({**rng.choice(doc["observations"]), "state": "pending"})


CLOSE_MUTATIONS: list[Mutation] = [
    _shift_amount,
    _swap_merchants,
    _drop,
    _repeat,
    _contradict,
    _other_batch_repeat,
    _unrelated_batch,
    _pending_twin,
    _set("source_id", [None], "ledger", "payouts"),
    _set("source_id", ["L0", "P0", "P1"], "ledger", "payouts"),
    _set("batch_ref", ["batch-01", "batch-03"], "ledger", "payouts"),
    _set("asset", ["USDT", "USDC"], *MONEY_LISTS),
    _set("scale", [2, 6, 18], *MONEY_LISTS),
    _set("kind", ["charge", "refund", "fee"], "ledger"),
    _set("merchant_ref", ["merchant-A", "merchant-Z"], "ledger", "payouts"),
    _set("receipt_ref", ["R0", "R1", "R9"], "payouts", "observations", "receipts"),
    _set("network_ref", ["other-testnet-fixture"], "receipts", "observations"),
    _set("state", ["pending"], "observations"),
    _set("observer_ref", ["operator"], "observations"),
    lambda rng, doc: doc["close"].update(batch_ref=rng.choice(["batch-01", "batch-03"])),
    lambda rng, doc: doc["close"].update(network_ref="other-testnet-fixture"),
    lambda rng, doc: doc.update(payouts=[]),
]


# --- payout close v1 -----------------------------------------------------------------------------


def consistent_close_v1(rng: Random) -> Doc:
    ledger, allocation = [], []
    for name in "ABC"[: rng.randint(1, 3)]:
        gross = rng.randint(1, rng.choice([100, 10**24]))
        refund = rng.choice([0, rng.randint(0, gross)])
        ref = f"merchant-{name}"
        ledger.append(
            {"merchant_ref": ref, "gross_minor": str(gross), "prior_refund_minor": str(refund)}
        )
        allocation.append(
            {"merchant_ref": ref, "receipt_ref": "R0", "amount_minor": str(gross - refund)}
        )
    asset, scale = rng.choice(UNITS)
    return {
        "schema": "payout-close-fixture/v1",
        "synthetic": True,
        "case_id": "random",
        "receipt": {
            "fixture_ref": "R0",
            "network_hint": NETWORK,
            "asset": asset,
            "scale": scale,
            "amount_minor": str(sum(int(row["amount_minor"]) for row in allocation)),
        },
        "merchant_ledger": ledger,
        "allocation": allocation,
    }


def _v1_shift(rng: Random, doc: Doc) -> None:
    row, key = rng.choice(
        [(doc["receipt"], "amount_minor")]
        + [(row, "prior_refund_minor") for row in doc["merchant_ledger"]]
        + [(row, "amount_minor") for row in doc["allocation"] or []]
    )
    row[key] = str(max(0, int(row[key]) + rng.choice([-1, 1, 200])))


def _v1_swap(rng: Random, doc: Doc) -> None:
    rows = doc["allocation"] or []
    if len(rows) > 1:
        rows[0]["amount_minor"], rows[1]["amount_minor"] = (
            rows[1]["amount_minor"],
            rows[0]["amount_minor"],
        )


def _v1_drop(rng: Random, doc: Doc) -> None:
    if doc["allocation"]:
        doc["allocation"].pop()


CLOSE_V1_MUTATIONS: list[Mutation] = [
    _v1_shift,
    _v1_swap,
    _v1_drop,
    _set("merchant_ref", ["merchant-A", "merchant-Z"], "allocation"),
    _set("receipt_ref", ["R9"], "allocation"),
    lambda rng, doc: doc.update(allocation=None),
    lambda rng, doc: doc.update(allocation=[]),
]


# --- order level ---------------------------------------------------------------------------------


def consistent_orders(rng: Random) -> Doc:
    orders, records = [], []

    def add(kind: str, source: str, order: str, unit: tuple[Any, Any], amount: str | None) -> None:
        records.append(
            {
                "source": source,
                "id": f"r{len(records)}",
                "order_ref": order,
                "kind": kind,
                "asset": unit[0],
                "scale": unit[1],
                "amount_minor": amount,
            }
        )

    for name in "abc"[: rng.randint(1, 3)]:
        unit = rng.choice(UNITS)
        orders.append({"id": name, "asset": unit[0], "scale": unit[1]})
        sale = rng.randint(1, rng.choice([100, 10**24]))
        refund = rng.randint(0, sale)
        fee = rng.randint(0, sale - refund)
        first = rng.randint(0, sale - refund - fee)
        add("charge", "order_ledger", name, unit, str(sale))
        add("refund", "order_ledger", name, unit, str(refund))
        add("fee", "order_ledger", name, unit, str(fee))
        add("payout", "payout_statement", name, unit, str(first))
        add("payout", "payout_statement", name, unit, str(sale - refund - fee - first))
        for kind in ("receipt", "anchor"):
            if rng.random() < 0.7:
                add(kind, "paychain_fixture", name, (None, None), None)
    return {
        "schema": "settlement-evidence/v1",
        "synthetic": True,
        "orders": orders,
        "records": records,
    }


def _order_drop(rng: Random, doc: Doc) -> None:
    if doc["records"]:
        doc["records"].pop(rng.randrange(len(doc["records"])))


def _order_repeat(rng: Random, doc: Doc) -> None:
    if doc["records"]:
        doc["records"].append(copy.deepcopy(rng.choice(doc["records"])))


def _order_shift(rng: Random, doc: Doc) -> None:
    rows = [row for row in doc["records"] if row["amount_minor"] is not None]
    if rows:
        row = rng.choice(rows)
        row["amount_minor"] = str(max(0, int(row["amount_minor"]) + rng.choice([-1, 1, 50])))


def _order_contradict(rng: Random, doc: Doc) -> None:
    _order_repeat(rng, doc)
    _order_shift(rng, doc)


def _order_unit(rng: Random, doc: Doc) -> None:
    rows = [row for row in doc["records"] if row["amount_minor"] is not None]
    if rows:
        rng.choice(rows).update(asset="USDT", scale=rng.choice([2, 6]))


ORDER_MUTATIONS: list[Mutation] = [
    _order_drop,
    _order_repeat,
    _order_shift,
    _order_contradict,
    _order_unit,
    _set("id", [None, "r0", "r1"], "records"),
    _set("order_ref", [None, "a", "b", "zz"], "records"),
]


# --- broken documents ----------------------------------------------------------------------------

BROKEN_VALUES: list[Any] = [
    None, True, 0, -1, 7, 19, "", "0", "01", "-1", "1.0", "1e3", "1" * 38, "1" * 39,
    "USDC", "usdc", "a b", "x\n", "\u00e9", "\uff11", [], {}, ["x"], "eip155:1", "-fixture",
]  # fmt: skip


def _paths(value: Any, path: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    if isinstance(value, dict):
        items: list[tuple[Any, Any]] = list(value.items())
    elif isinstance(value, list):
        items = list(enumerate(value))
    else:
        return [path]
    return [path, *(found for key, inner in items for found in _paths(inner, (*path, key)))]


def broken(rng: Random, doc: Doc) -> Any:
    """Replace, remove or add one thing anywhere in the document. Usually it becomes invalid."""
    path = rng.choice([path for path in _paths(doc) if path])
    parent: Any = doc
    for key in path[:-1]:
        parent = parent[key]
    action = rng.random()
    if action < 0.75:
        parent[path[-1]] = copy.deepcopy(rng.choice(BROKEN_VALUES))
    elif isinstance(parent, dict) and action < 0.9:
        del parent[path[-1]]
    elif isinstance(parent, dict):
        parent["extra"] = "x"
    return doc


def garbled(rng: Random, doc: Doc) -> bytes:
    """The document as text that a careless parser accepts and a strict one refuses, or nearly."""
    text = json.dumps(doc)
    choice = rng.randrange(9)
    if choice == 0:
        text = text.replace('"synthetic": true', '"synthetic": false, "synthetic": true')
    elif choice == 1:
        text = text.replace('"synthetic": true', '"synthetic": true, "\\u0073ynthetic": true')
    elif choice == 2:
        text = text.replace('"scale": 6', '"scale": 6.0').replace('"scale": 0', '"scale": 0e0')
    elif choice == 3:
        text = text.replace('"scale": 6', '"scale": 1e999').replace('"scale": 0', '"scale": NaN')
    elif choice == 4:
        text += rng.choice([" ", "\n", "x", "{}", ","])
    elif choice == 5:
        return b"\xef\xbb\xbf" + text.encode()
    elif choice == 6:
        return text.encode("utf-16")
    elif choice == 7:
        return text.encode()[:-1] + b"\xff}"
    else:
        text = json.dumps(doc, indent=rng.choice([None, 1, 2]), ensure_ascii=False)
    return text.encode("utf-8", "surrogatepass")


STORIES = [
    (consistent_close, CLOSE_MUTATIONS),
    (consistent_close_v1, CLOSE_V1_MUTATIONS),
    (consistent_orders, ORDER_MUTATIONS),
]


def document(rng: Random) -> Doc:
    """A consistent story with up to three faults. The document itself follows its contract."""
    story, mutations = rng.choices(STORIES, weights=[6, 1, 3])[0]
    doc = story(rng)
    for _ in range(rng.choice([0, 1, 1, 1, 2, 3])):
        rng.choice(mutations)(rng, doc)
    return doc


def inputs(seed: int, count: int) -> list[bytes]:
    """Encoded documents. About one in five is broken or garbled and mostly has to be refused."""
    rng = Random(seed)
    result = []
    for _ in range(count):
        doc = document(rng)
        kind = rng.random()
        if kind < 0.08:
            result.append(garbled(rng, doc))
        elif kind < 0.2:
            result.append(json.dumps(broken(rng, doc)).encode())
        else:
            result.append(json.dumps(doc).encode())
    return result
