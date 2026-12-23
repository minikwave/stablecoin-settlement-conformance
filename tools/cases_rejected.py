"""Inputs that every implementation must refuse. Each one breaks exactly one rule."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from cases_v2 import CASES

Doc = dict[str, Any]
Change = Callable[[Doc], None]


def _first(name: str, key: str, value: Any) -> Change:
    def change(doc: Doc) -> None:
        doc[name][0][key] = value

    return change


def _close(key: str, value: Any) -> Change:
    def change(doc: Doc) -> None:
        doc["close"][key] = value

    return change


def _top(key: str, value: Any) -> Change:
    def change(doc: Doc) -> None:
        doc[key] = value

    return change


def _without_batch(doc: Doc) -> None:
    del doc["ledger"][0]["batch_ref"]


def _repeat_first(name: str) -> Change:
    def change(doc: Doc) -> None:
        doc[name].append(copy.deepcopy(doc[name][0]))

    return change


# name: (title in English, title in Korean, what to change in a valid document)
CLOSE_V2 = {
    "amount-with-decimal-point": (
        "Amount written as 90.5",
        "소수점이 든 금액 90.5",
        _first("payouts", "amount_minor", "90.5"),
    ),
    "amount-as-json-number": (
        "Amount written as a JSON number",
        "문자열이 아닌 숫자로 적은 금액",
        _first("payouts", "amount_minor", 90000000),
    ),
    "amount-with-leading-zero": (
        "Amount with a leading zero",
        "앞에 0이 붙은 금액",
        _first("payouts", "amount_minor", "090000000"),
    ),
    "amount-negative": (
        "Negative amount",
        "음수 금액",
        _first("payouts", "amount_minor", "-90000000"),
    ),
    "amount-too-long": (
        "Amount with 39 digits",
        "39자리 금액",
        _first("payouts", "amount_minor", "1" * 39),
    ),
    "scale-out-of-range": ("Scale of 19", "소수 19자리", _close("scale", 19)),
    "asset-in-lower-case": (
        "Asset code in lower case",
        "소문자 자산 코드",
        _close("asset", "usdc"),
    ),
    "real-network-name": (
        "Real chain identifier instead of a fixture name",
        "픽스처 이름 대신 실제 체인 식별자",
        _close("network_ref", "eip155:8453"),
    ),
    "not-marked-synthetic": (
        "Document not marked as synthetic",
        "합성 데이터 표시가 없는 문서",
        _top("synthetic", False),
    ),
    "unknown-ledger-kind": (
        "Ledger row of an undefined kind",
        "정의되지 않은 원장 종류",
        _first("ledger", "kind", "chargeback"),
    ),
    "unknown-field": (
        "Row with a field the contract does not define",
        "규격에 없는 항목이 든 행",
        _first("payouts", "memo", "ok"),
    ),
    "missing-field": ("Ledger row without a batch", "배치가 빠진 원장 행", _without_batch),
    "no-receipt": (
        "Document without any receipt",
        "영수증이 하나도 없는 문서",
        _top("receipts", []),
    ),
}

CLOSE_V1 = {
    "repeated-merchant-row": (
        "Merchant listed twice in the allocation",
        "배분에 같은 가맹점이 두 번",
        _repeat_first("allocation"),
    ),
    "not-marked-synthetic": (
        "Document not marked as synthetic",
        "합성 데이터 표시가 없는 문서",
        _top("synthetic", False),
    ),
}

ORDER_V1 = {
    "repeated-order-id": ("Order listed twice", "같은 주문이 두 번", _repeat_first("orders")),
    "payout-from-the-ledger": (
        "Payout record that comes from the ledger",
        "원장에서 나온 지급 기록",
        lambda doc: doc["records"][3].update(source="order_ledger"),
    ),
    "receipt-with-an-amount": (
        "Receipt record that carries an amount",
        "금액이 적힌 영수증 기록",
        lambda doc: doc["records"][4].update(amount_minor="1"),
    ),
}


def valid_v2_document() -> Doc:
    return CASES[0].document()
