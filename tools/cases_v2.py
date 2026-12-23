"""Payout-close v2 cases: the situation, and the answer that follows from the rules.

The labels are written down separately and never copied from the oracle. The tests compare the two,
so an error in either one shows up. All names, IDs and amounts are invented.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

NETWORK = "paychain-testnet-fixture"
RECEIPT = "synthetic-omnibus-190"
USDC = ("USDC", 6)
A, B, C = "merchant-A", "merchant-B", "merchant-C"

Row = dict[str, Any]


def usdc(amount: str) -> str:
    """'88.5' becomes '88500000': USDC written in its smallest unit."""
    whole, _, part = amount.partition(".")
    return str(int(whole + part.ljust(6, "0")))


def _amount(text: str, unit: tuple[str, int]) -> Row:
    return {
        "asset": unit[0],
        "scale": unit[1],
        "amount_minor": usdc(text) if unit == USDC else text,
    }


def receipt(ref: str, amount: str, unit: tuple[str, int] = USDC, network: str = NETWORK) -> Row:
    return {"receipt_ref": ref, "network_ref": network, **_amount(amount, unit)}


def seen(
    ref: str,
    amount: str,
    unit: tuple[str, int] = USDC,
    network: str = NETWORK,
    observer: str = "observer-demo",
    state: str = "confirmed",
) -> Row:
    return {
        "observer_ref": observer,
        "receipt_ref": ref,
        "network_ref": network,
        **_amount(amount, unit),
        "state": state,
    }


def entry(
    source_id: str | None,
    merchant: str,
    kind: str,
    amount: str,
    batch: str = "batch-02",
    unit: tuple[str, int] = USDC,
) -> Row:
    return {
        "source_id": source_id,
        "merchant_ref": merchant,
        "batch_ref": batch,
        "kind": kind,
        **_amount(amount, unit),
    }


def payout(
    source_id: str | None,
    merchant: str,
    amount: str,
    ref: str = RECEIPT,
    batch: str = "batch-02",
    unit: tuple[str, int] = USDC,
) -> Row:
    return {
        "source_id": source_id,
        "merchant_ref": merchant,
        "batch_ref": batch,
        "receipt_ref": ref,
        **_amount(amount, unit),
    }


def base() -> Row:
    """One receipt of 190. A sold 100 and refunded 10, B sold 100. Paid 90 and 100."""
    return {
        "close": {
            "batch_ref": "batch-02",
            "operator_ref": "operator-demo",
            "network_ref": NETWORK,
            "asset": "USDC",
            "scale": 6,
        },
        "receipts": [receipt(RECEIPT, "190")],
        "observations": [seen(RECEIPT, "190")],
        "ledger": [
            entry("A-sale-1", A, "charge", "100"),
            entry("A-refund-1", A, "refund", "10"),
            entry("B-sale-1", B, "charge", "100"),
        ],
        "payouts": [payout("A-payout-1", A, "90"), payout("B-payout-1", B, "100")],
    }


@dataclass(frozen=True)
class Case:
    name: str
    title: tuple[str, str]  # English, Korean
    story: tuple[str, str]
    verdict: str
    codes: tuple[str, ...]
    total_only: str
    merchants: dict[str, tuple[str | None, str | None]]  # expected and allocated, smallest unit
    change: Callable[[Row], None] = field(default=lambda doc: None)

    def document(self) -> Row:
        doc = base()
        self.change(doc)
        return {
            "schema": "payout-close-fixture/v2",
            "synthetic": True,
            "case_id": self.name,
            **copy.deepcopy(doc),
        }


# --- what happened in each case -------------------------------------------------------------


def _refund_in_next_batch(doc: Row) -> None:
    doc["ledger"] = [
        entry("A-sale-0", A, "charge", "50", batch="batch-01"),
        entry("A-refund-0", A, "refund", "10"),
        entry("A-sale-1", A, "charge", "100"),
        entry("B-sale-1", B, "charge", "100"),
    ]
    doc["payouts"].insert(
        0, payout("A-payout-0", A, "50", ref="synthetic-previous-50", batch="batch-01")
    )


def _split_receipts(doc: Row) -> None:
    doc["receipts"] = [receipt("synthetic-first-160", "160"), receipt("synthetic-second-30", "30")]
    doc["observations"] = [seen("synthetic-first-160", "160"), seen("synthetic-second-30", "30")]


def _split_across_receipts(doc: Row) -> None:
    _split_receipts(doc)
    doc["payouts"] = [
        payout("A-payout-1", A, "60", ref="synthetic-first-160"),
        payout("A-payout-2", A, "30", ref="synthetic-second-30"),
        payout("B-payout-1", B, "100", ref="synthetic-first-160"),
    ]


def _exact_duplicates(doc: Row) -> None:
    doc["receipts"].append(copy.deepcopy(doc["receipts"][0]))
    doc["ledger"].insert(2, copy.deepcopy(doc["ledger"][1]))
    doc["payouts"].append(copy.deepcopy(doc["payouts"][0]))


def _fees_netted(doc: Row) -> None:
    doc["receipts"] = [receipt("synthetic-omnibus-187", "187")]
    doc["observations"] = [seen("synthetic-omnibus-187", "187")]
    doc["ledger"] += [entry("A-fee-1", A, "fee", "1.5"), entry("B-fee-1", B, "fee", "1.5")]
    doc["payouts"] = [
        payout("A-payout-1", A, "88.5", ref="synthetic-omnibus-187"),
        payout("B-payout-1", B, "98.5", ref="synthetic-omnibus-187"),
    ]


def _nothing_to_pay(doc: Row) -> None:
    doc["ledger"] += [entry("C-sale-1", C, "charge", "10"), entry("C-refund-1", C, "refund", "10")]


def _other_batch_noise(doc: Row) -> None:
    earlier: dict[str, Any] = {"batch": "batch-01"}
    doc["ledger"] += [
        entry(None, A, "charge", "5", **earlier),
        entry("C-sale-0", C, "charge", "7", **earlier),
        entry("C-sale-0", C, "charge", "7", **earlier),
    ]
    doc["payouts"] += [
        payout("C-payout-0", C, "7", ref="synthetic-previous-7", **earlier),
        payout("C-payout-0", C, "6", ref="synthetic-previous-7", **earlier),
    ]
    doc["observations"].append(seen("synthetic-previous-7", "7", state="pending"))


def _two_observers(doc: Row) -> None:
    doc["observations"].append(
        seen(RECEIPT, "190", observer="second-observer-demo", state="pending")
    )


def _refund_on_wrong_merchant(doc: Row) -> None:
    _refund_in_next_batch(doc)
    doc["payouts"][1:] = [payout("A-payout-1", A, "100"), payout("B-payout-1", B, "90")]


def _refund_not_deducted(doc: Row) -> None:
    _remainder(doc)
    doc["payouts"][0].update(_amount("100", USDC))


def _refund_left_in_closed_batch(doc: Row) -> None:
    _refund_in_next_batch(doc)
    doc["ledger"][1]["batch_ref"] = "batch-01"


def _one_unit_swap(doc: Row) -> None:
    token = ("TEST18", 18)
    total = "3580246791358024679135801"
    doc["close"].update(asset=token[0], scale=token[1])
    doc["receipts"] = [receipt("synthetic-omnibus-18dp", total, unit=token)]
    doc["observations"] = [seen("synthetic-omnibus-18dp", total, unit=token)]
    doc["ledger"] = [
        entry("A-sale-1", A, "charge", "1234567890123456789012345", unit=token),
        entry("B-sale-1", B, "charge", "2345678901234567890123456", unit=token),
    ]
    doc["payouts"] = [
        payout(
            "A-payout-1", A, "1234567890123456789012344", ref="synthetic-omnibus-18dp", unit=token
        ),
        payout(
            "B-payout-1", B, "2345678901234567890123457", ref="synthetic-omnibus-18dp", unit=token
        ),
    ]


def _conflicting_payout_id(doc: Row) -> None:
    doc["payouts"].append(payout("A-payout-1", A, "80"))


def _payout_in_two_batches(doc: Row) -> None:
    doc["payouts"].insert(0, payout("A-payout-1", A, "90", batch="batch-01"))


def _conflicting_refund_id(doc: Row) -> None:
    doc["ledger"].append(entry("A-refund-1", A, "refund", "12"))


def _conflicting_receipt(doc: Row) -> None:
    doc["receipts"].append(receipt(RECEIPT, "180"))


def _payout_in_other_asset(doc: Row) -> None:
    doc["payouts"][0] = payout("A-payout-1", A, "90000000", unit=("USDT", 6))


def _payout_in_other_scale(doc: Row) -> None:
    doc["payouts"][0] = payout("A-payout-1", A, "9000", unit=("USDC", 2))


def _sale_in_other_asset(doc: Row) -> None:
    doc["ledger"].append(entry("A-sale-2", A, "charge", "1500", unit=("JPY", 0)))


def _receipt_in_other_asset(doc: Row) -> None:
    doc["receipts"] = [receipt(RECEIPT, "190000000", unit=("USDT", 6))]
    doc["observations"] = [seen(RECEIPT, "190000000", unit=("USDT", 6))]


def _receipt_on_other_network(doc: Row) -> None:
    doc["receipts"][0]["network_ref"] = "other-testnet-fixture"
    doc["observations"][0]["network_ref"] = "other-testnet-fixture"


def _observation_conflict(doc: Row) -> None:
    doc["observations"] = [seen(RECEIPT, "180")]


def _observers_disagree(doc: Row) -> None:
    doc["observations"].append(seen(RECEIPT, "180", observer="second-observer-demo"))


def _observed_elsewhere(doc: Row) -> None:
    doc["observations"] = [seen(RECEIPT, "190", network="other-testnet-fixture")]


def _unknown_receipt(doc: Row) -> None:
    doc["payouts"][0]["receipt_ref"] = "synthetic-unlisted-90"


def _unknown_merchant(doc: Row) -> None:
    doc["payouts"][1] = payout("C-payout-1", C, "100")


def _over_allocated(doc: Row) -> None:
    doc["receipts"] = [receipt("synthetic-omnibus-180", "180")]
    doc["observations"] = [seen("synthetic-omnibus-180", "180")]
    for row in doc["payouts"]:
        row["receipt_ref"] = "synthetic-omnibus-180"


def _refund_exceeds_sales(doc: Row) -> None:
    doc["receipts"] = [receipt("synthetic-omnibus-100", "100")]
    doc["observations"] = [seen("synthetic-omnibus-100", "100")]
    doc["ledger"] = [
        entry("A-sale-1", A, "charge", "10"),
        entry("A-refund-1", A, "refund", "30"),
        entry("B-sale-1", B, "charge", "100"),
    ]
    doc["payouts"] = [payout("B-payout-1", B, "100", ref="synthetic-omnibus-100")]


def _second_split_missing(doc: Row) -> None:
    _split_across_receipts(doc)
    del doc["payouts"][1]


def _no_payout_rows(doc: Row) -> None:
    doc["payouts"] = []


def _one_merchant_missing(doc: Row) -> None:
    del doc["payouts"][1]


def _payout_without_id(doc: Row) -> None:
    doc["payouts"][1]["source_id"] = None


def _sale_without_id(doc: Row) -> None:
    doc["ledger"][2]["source_id"] = None


def _not_observed(doc: Row) -> None:
    doc["observations"] = []


def _self_attested(doc: Row) -> None:
    doc["observations"] = [seen(RECEIPT, "190", observer="operator-demo")]


def _pending(doc: Row) -> None:
    doc["observations"] = [seen(RECEIPT, "190", state="pending")]


def _remainder(doc: Row) -> None:
    doc["receipts"] = [receipt("synthetic-omnibus-200", "200")]
    doc["observations"] = [seen("synthetic-omnibus-200", "200")]
    for row in doc["payouts"]:
        row["receipt_ref"] = "synthetic-omnibus-200"


def _wrong_batch(doc: Row) -> None:
    doc["close"]["batch_ref"] = "batch-03"


PAID = {A: ("90000000", "90000000"), B: ("100000000", "100000000")}
MATCH, BLOCK, OPEN = "FIXTURE_MATCH", "BLOCK", "INCONCLUSIVE"

CASES = [
    # --- must close ---------------------------------------------------------------------------
    Case(
        "one-receipt-all-agree",
        ("One receipt, every merchant agrees", "영수증 한 건, 가맹점 금액 모두 일치"),
        (
            "A refund of 10 is deducted from merchant A in the same batch. "
            "Both payouts match the ledger.",
            "가맹점 A의 환불 10이 같은 배치에서 차감됐고, 두 가맹점의 지급액이 원장과 같습니다.",
        ),
        MATCH,
        (),
        "MATCH",
        PAID,
    ),
    Case(
        "refund-in-next-batch",
        (
            "Refund for an earlier sale, deducted in this batch",
            "지난 배치 판매의 환불을 이번 배치에서 차감",
        ),
        (
            "Merchant A's sale of 50 was paid out in batch-01. Its refund of 10 was approved later "
            "and belongs to batch-02. The export mixes rows of both batches.",
            "가맹점 A의 판매 50은 batch-01에서 이미 지급됐습니다. 나중에 승인된 환불 10은 "
            "batch-02에 속합니다. 내보내기 파일에는 두 배치의 행이 섞여 있습니다.",
        ),
        MATCH,
        (),
        "MATCH",
        PAID,
        _refund_in_next_batch,
    ),
    Case(
        "split-across-receipts",
        (
            "One merchant paid in two parts from two receipts",
            "한 가맹점을 영수증 두 건으로 나눠 지급",
        ),
        (
            "Merchant A receives 60 from the first receipt and 30 from the second.",
            "가맹점 A가 첫 번째 영수증에서 60, 두 번째 영수증에서 30을 받습니다.",
        ),
        MATCH,
        (),
        "MATCH",
        PAID,
        _split_across_receipts,
    ),
    Case(
        "exact-duplicate-rows",
        ("Export repeats rows word for word", "내보내기 파일에 똑같은 행이 반복"),
        (
            "The receipt, the refund and one payout each appear twice. "
            "Counting them twice would raise a false alarm.",
            "영수증, 환불, 지급 행이 하나씩 두 번 나옵니다. 두 번 세면 정상 배치를 막게 됩니다.",
        ),
        MATCH,
        ("EXACT_DUPLICATE_IGNORED",),
        "MATCH",
        PAID,
        _exact_duplicates,
    ),
    Case(
        "fees-netted",
        ("Fees deducted before payout", "수수료를 뺀 뒤 지급"),
        (
            "A fee of 1.5 per merchant lowers what they are owed to 88.5 and 98.5.",
            "가맹점마다 수수료 1.5를 빼서 받을 금액이 88.5와 98.5가 됩니다.",
        ),
        MATCH,
        (),
        "MATCH",
        {A: ("88500000", "88500000"), B: ("98500000", "98500000")},
        _fees_netted,
    ),
    Case(
        "nothing-to-pay-merchant",
        ("Merchant with nothing left to pay", "지급할 금액이 남지 않은 가맹점"),
        (
            "Merchant C sold 10 and refunded 10. It has no payout row, and none is needed.",
            "가맹점 C는 10을 팔고 10을 환불했습니다. 지급 행이 없는 것이 정상입니다.",
        ),
        MATCH,
        (),
        "MATCH",
        {**PAID, C: ("0", "0")},
        _nothing_to_pay,
    ),
    Case(
        "other-batch-noise",
        ("Faulty rows that belong to another batch", "다른 배치에 속한 잘못된 행"),
        (
            "The export also holds batch-01 rows without an ID, repeated and contradicting, and an "
            "observation of an unrelated receipt. None of it concerns batch-02.",
            "내보내기 파일에 식별자가 없거나 반복되거나 서로 어긋나는 batch-01의 행과, 관계없는 "
            "영수증의 관측 기록이 들어 있습니다. batch-02와는 상관이 없습니다.",
        ),
        MATCH,
        (),
        "MATCH",
        PAID,
        _other_batch_noise,
    ),
    Case(
        "second-observer-still-pending",
        ("Two observers, one of them behind", "관측자 두 곳 가운데 한 곳이 아직 대기"),
        (
            "One independent observer has confirmed the receipt. "
            "Another sees the same receipt, still pending.",
            "독립 관측자 한 곳이 영수증을 확정으로 봤습니다. "
            "다른 한 곳은 같은 영수증을 아직 대기로 보고 있습니다.",
        ),
        MATCH,
        (),
        "MATCH",
        PAID,
        _two_observers,
    ),
    # --- must not close: the records contradict each other ------------------------------------
    Case(
        "refund-charged-to-wrong-merchant",
        (
            "Merchant A's refund deducted from merchant B",
            "가맹점 A의 환불을 가맹점 B에서 차감",
        ),
        (
            "A is overpaid by 10 and B is short by 10. The receipt still equals the ledger total.",
            "A는 10을 더 받고 B는 10을 덜 받았습니다. 영수증 금액은 원장 합계와 여전히 같습니다.",
        ),
        BLOCK,
        ("MERCHANT_ALLOCATION_MISMATCH",),
        "MATCH",
        {A: ("90000000", "100000000"), B: ("100000000", "90000000")},
        _refund_on_wrong_merchant,
    ),
    Case(
        "refund-not-deducted",
        ("Refund never deducted", "차감되지 않은 환불"),
        (
            "Merchant A is paid its full 100 although 10 was refunded. "
            "The receipt of 200 covers it, so nobody is short.",
            "10을 환불했는데도 가맹점 A에 100이 그대로 지급됐습니다. "
            "영수증이 200이라 덜 받은 곳은 없습니다.",
        ),
        BLOCK,
        ("MERCHANT_ALLOCATION_MISMATCH",),
        "MISMATCH",
        {A: ("90000000", "100000000"), B: ("100000000", "100000000")},
        _refund_not_deducted,
    ),
    Case(
        "refund-left-in-closed-batch",
        (
            "Refund deducted now but booked to the closed batch",
            "이번에 차감한 환불이 원장에는 지난 배치로 기록",
        ),
        (
            "The ledger still lists the refund under batch-01, so this batch owes merchant A 100. "
            "The payout deducted it anyway.",
            "원장에는 환불이 batch-01로 남아 있어 이번 배치에서 A가 받을 금액은 100입니다. "
            "실제 지급에서는 환불이 차감됐습니다.",
        ),
        BLOCK,
        ("MERCHANT_ALLOCATION_MISMATCH",),
        "MISMATCH",
        {A: ("100000000", "90000000"), B: ("100000000", "100000000")},
        _refund_left_in_closed_batch,
    ),
    Case(
        "one-unit-swap-large-amounts",
        ("One-unit swap in 18-decimal amounts", "소수 18자리 금액에서 최소 단위 1이 뒤바뀜"),
        (
            "Merchant A is short by the smallest unit and merchant B is over by it. "
            "Floating-point arithmetic cannot see the difference.",
            "가맹점 A가 최소 단위 1만큼 덜 받고 B가 그만큼 더 받았습니다. "
            "부동소수점 계산으로는 이 차이가 보이지 않습니다.",
        ),
        BLOCK,
        ("MERCHANT_ALLOCATION_MISMATCH",),
        "MATCH",
        {
            A: ("1234567890123456789012345", "1234567890123456789012344"),
            B: ("2345678901234567890123456", "2345678901234567890123457"),
        },
        _one_unit_swap,
    ),
    Case(
        "conflicting-payout-id",
        ("One payout ID with two amounts", "지급 번호 하나에 금액이 둘"),
        (
            "The statement lists A-payout-1 as 90 and as 80. Neither can be trusted, "
            "so merchant A's total is unknown.",
            "명세에 A-payout-1이 90으로도, 80으로도 나옵니다. 어느 쪽도 믿을 수 없어 "
            "가맹점 A의 지급액을 정할 수 없습니다.",
        ),
        BLOCK,
        ("CONFLICTING_RECORD",),
        "MATCH",
        {A: ("90000000", None), B: ("100000000", "100000000")},
        _conflicting_payout_id,
    ),
    Case(
        "payout-claimed-in-two-batches",
        ("Same payout used to close two batches", "지급 한 건으로 두 배치를 마감"),
        (
            "A-payout-1 appears under batch-01 and again under batch-02. "
            "One transfer cannot settle both.",
            "A-payout-1이 batch-01에도, batch-02에도 나옵니다. 이체 한 건으로 두 배치를 "
            "정산할 수는 없습니다.",
        ),
        BLOCK,
        ("CONFLICTING_RECORD",),
        "MATCH",
        {A: ("90000000", None), B: ("100000000", "100000000")},
        _payout_in_two_batches,
    ),
    Case(
        "conflicting-refund-id",
        ("One refund ID with two amounts", "환불 번호 하나에 금액이 둘"),
        (
            "The ledger lists A-refund-1 as 10 and as 12, "
            "so what merchant A is owed cannot be stated.",
            "원장에 A-refund-1이 10으로도, 12로도 나옵니다. 가맹점 A가 받을 금액을 정할 수 없습니다.",
        ),
        BLOCK,
        ("CONFLICTING_RECORD",),
        "NOT_COMPARABLE",
        {A: (None, "90000000"), B: ("100000000", "100000000")},
        _conflicting_refund_id,
    ),
    Case(
        "conflicting-receipt",
        ("One receipt reference with two amounts", "영수증 번호 하나에 금액이 둘"),
        (
            "The operator's export lists the same receipt as 190 and as 180.",
            "운영사 내보내기 파일에 같은 영수증이 190으로도, 180으로도 나옵니다.",
        ),
        BLOCK,
        ("CONFLICTING_RECORD",),
        "NOT_COMPARABLE",
        PAID,
        _conflicting_receipt,
    ),
    Case(
        "payout-in-other-asset",
        ("Payout row in another stablecoin", "다른 스테이블코인으로 적힌 지급 행"),
        (
            "Merchant A's payout of 90 is recorded in USDT while the batch settles in USDC. "
            "The numbers are equal, the assets are not.",
            "배치는 USDC로 정산하는데 가맹점 A의 지급 90은 USDT로 적혀 있습니다. "
            "숫자는 같고 자산은 다릅니다.",
        ),
        BLOCK,
        ("ASSET_OR_SCALE_MISMATCH",),
        "MATCH",
        {A: ("90000000", None), B: ("100000000", "100000000")},
        _payout_in_other_asset,
    ),
    Case(
        "payout-in-other-scale",
        ("Payout row with another decimal scale", "소수 자릿수가 다른 지급 행"),
        (
            "Merchant A's payout is recorded as 9000 at scale 2. It reads as 90.00 on a screen, "
            "but its unit is not the unit of the batch.",
            "가맹점 A의 지급이 소수 2자리 기준 9000으로 적혀 있습니다. 화면에는 90.00으로 보이지만 "
            "배치의 단위와 다릅니다.",
        ),
        BLOCK,
        ("ASSET_OR_SCALE_MISMATCH",),
        "MATCH",
        {A: ("90000000", None), B: ("100000000", "100000000")},
        _payout_in_other_scale,
    ),
    Case(
        "sale-in-other-asset",
        ("Sale booked in another asset", "다른 자산으로 기록된 판매"),
        (
            "One of merchant A's sales is booked in JPY. No exchange rate is given, "
            "so none is assumed.",
            "가맹점 A의 판매 한 건이 JPY로 기록돼 있습니다. 환율이 주어지지 않아 환산하지 않습니다.",
        ),
        BLOCK,
        ("ASSET_OR_SCALE_MISMATCH",),
        "NOT_COMPARABLE",
        {A: (None, "90000000"), B: ("100000000", "100000000")},
        _sale_in_other_asset,
    ),
    Case(
        "receipt-in-other-asset",
        ("Receipt in another stablecoin", "다른 스테이블코인으로 된 영수증"),
        (
            "The receipt and its observation are in USDT. Every merchant amount is in USDC.",
            "영수증과 관측 기록은 USDT이고 가맹점 금액은 모두 USDC입니다.",
        ),
        BLOCK,
        ("ASSET_OR_SCALE_MISMATCH",),
        "NOT_COMPARABLE",
        PAID,
        _receipt_in_other_asset,
    ),
    Case(
        "receipt-on-other-network",
        ("Receipt on another network", "다른 네트워크에 있는 영수증"),
        (
            "The amount is right and an observer confirms it, "
            "but on a network this batch does not settle on.",
            "금액이 맞고 관측자도 확인했지만, 이 배치가 정산하는 네트워크가 아닌 곳에 있습니다.",
        ),
        BLOCK,
        ("NETWORK_REF_MISMATCH",),
        "MATCH",
        PAID,
        _receipt_on_other_network,
    ),
    Case(
        "receipt-observation-conflict",
        ("Observer saw a different amount", "관측자가 본 금액이 다름"),
        (
            "The operator reports 190. The independent observer saw 180.",
            "운영사는 190이라고 보고했고 독립 관측자는 180을 봤습니다.",
        ),
        BLOCK,
        ("RECEIPT_OBSERVATION_CONFLICT",),
        "MATCH",
        PAID,
        _observation_conflict,
    ),
    Case(
        "observers-disagree",
        ("Two independent observers disagree", "독립 관측자 두 곳의 내용이 다름"),
        (
            "One observer confirms 190 as reported. The other saw 180.",
            "한 곳은 보고된 대로 190을 확인했고 다른 곳은 180을 봤습니다.",
        ),
        BLOCK,
        ("RECEIPT_OBSERVATION_CONFLICT",),
        "MATCH",
        PAID,
        _observers_disagree,
    ),
    Case(
        "observed-on-other-network",
        ("Observer saw the receipt on another network", "관측자가 다른 네트워크에서 본 영수증"),
        (
            "The operator reports the receipt on the agreed network. "
            "The observer saw the same amount somewhere else.",
            "운영사는 약정한 네트워크의 영수증이라고 보고했습니다. "
            "관측자는 같은 금액을 다른 네트워크에서 봤습니다.",
        ),
        BLOCK,
        ("RECEIPT_OBSERVATION_CONFLICT",),
        "MATCH",
        PAID,
        _observed_elsewhere,
    ),
    Case(
        "payout-cites-unknown-receipt",
        ("Payout cites a receipt nobody listed", "목록에 없는 영수증을 가리키는 지급"),
        (
            "Merchant A's payout points to synthetic-unlisted-90. "
            "The listed receipt is left with 90 unexplained.",
            "가맹점 A의 지급이 synthetic-unlisted-90을 가리킵니다. "
            "목록에 있는 영수증에는 설명되지 않는 90이 남습니다.",
        ),
        BLOCK,
        ("RECEIPT_NOT_FULLY_ALLOCATED", "UNKNOWN_RECEIPT"),
        "MATCH",
        PAID,
        _unknown_receipt,
    ),
    Case(
        "payout-to-unknown-merchant",
        ("Payout to a merchant outside the ledger", "원장에 없는 가맹점에 지급"),
        (
            "Merchant B's 100 went to merchant C, who has no sales in this batch.",
            "가맹점 B가 받을 100이 이 배치에 판매가 없는 가맹점 C에게 갔습니다.",
        ),
        BLOCK,
        ("MISSING_MERCHANT_ALLOCATION", "UNKNOWN_MERCHANT"),
        "MATCH",
        {A: ("90000000", "90000000"), B: ("100000000", "0")},
        _unknown_merchant,
    ),
    Case(
        "receipt-over-allocated",
        ("Payouts exceed the receipt", "지급 합계가 영수증보다 큼"),
        (
            "Both merchants are shown as paid in full, 190 in all, from a receipt of 180.",
            "두 가맹점 모두 전액, 합계 190을 받은 것으로 나오지만 영수증은 180입니다.",
        ),
        BLOCK,
        ("RECEIPT_OVER_ALLOCATED",),
        "MISMATCH",
        PAID,
        _over_allocated,
    ),
    Case(
        "refund-exceeds-sales",
        ("Merchant refunded more than it sold", "판매보다 환불이 많은 가맹점"),
        (
            "Merchant A sold 10 and refunded 30. Moving the remaining 20 to a later batch needs "
            "a rule that this version does not define.",
            "가맹점 A는 10을 팔고 30을 환불했습니다. 남은 20을 다음 배치로 넘기는 규칙은 "
            "이 버전에서 다루지 않습니다.",
        ),
        BLOCK,
        ("NEGATIVE_EXPECTED_AMOUNT",),
        "MISMATCH",
        {A: ("-20000000", "0"), B: ("100000000", "100000000")},
        _refund_exceeds_sales,
    ),
    Case(
        "second-split-missing",
        ("Second part of a split payout has no row", "나눠 지급한 두 번째 행이 없음"),
        (
            "Merchant A is owed 90 and the statement shows 60. "
            "The second receipt of 30 is not allocated to anyone.",
            "가맹점 A가 받을 금액은 90인데 명세에는 60만 있습니다. "
            "두 번째 영수증 30은 누구에게도 배분되지 않았습니다.",
        ),
        BLOCK,
        ("MERCHANT_ALLOCATION_MISMATCH", "RECEIPT_NOT_FULLY_ALLOCATED"),
        "MATCH",
        {A: ("90000000", "60000000"), B: ("100000000", "100000000")},
        _second_split_missing,
    ),
    # --- must not close: the records are not enough -------------------------------------------
    Case(
        "no-payout-rows",
        ("Money moved, payout statement absent", "돈은 움직였지만 지급 명세가 없음"),
        (
            "The receipt is confirmed, but nothing shows who was paid.",
            "영수증은 확인됐지만 누가 받았는지 보여 주는 기록이 없습니다.",
        ),
        OPEN,
        ("MISSING_MERCHANT_ALLOCATION", "RECEIPT_NOT_FULLY_ALLOCATED"),
        "MATCH",
        {A: ("90000000", "0"), B: ("100000000", "0")},
        _no_payout_rows,
    ),
    Case(
        "one-merchant-missing",
        ("Payout row of one merchant absent", "가맹점 한 곳의 지급 행이 없음"),
        (
            "Merchant A matches. Merchant B has no payout row and the receipt has 100 unexplained.",
            "가맹점 A는 맞습니다. 가맹점 B는 지급 행이 없고 영수증에 설명되지 않는 100이 남습니다.",
        ),
        OPEN,
        ("MISSING_MERCHANT_ALLOCATION", "RECEIPT_NOT_FULLY_ALLOCATED"),
        "MATCH",
        {A: ("90000000", "90000000"), B: ("100000000", "0")},
        _one_merchant_missing,
    ),
    Case(
        "payout-without-id",
        ("Payout row without an ID", "식별자가 없는 지급 행"),
        (
            "Merchant B's payout looks right, but without an ID it cannot be told apart "
            "from a repeat.",
            "가맹점 B의 지급은 맞아 보이지만 식별자가 없어 반복된 행인지 구분할 수 없습니다.",
        ),
        OPEN,
        ("MISSING_SOURCE_ID",),
        "MATCH",
        {A: ("90000000", "90000000"), B: ("100000000", None)},
        _payout_without_id,
    ),
    Case(
        "sale-without-id",
        ("Sale without an ID", "식별자가 없는 판매 행"),
        (
            "Merchant B's sale has no ID, so what B is owed cannot be stated.",
            "가맹점 B의 판매에 식별자가 없어 B가 받을 금액을 정할 수 없습니다.",
        ),
        OPEN,
        ("MISSING_SOURCE_ID",),
        "NOT_COMPARABLE",
        {A: ("90000000", "90000000"), B: (None, "100000000")},
        _sale_without_id,
    ),
    Case(
        "receipt-not-observed",
        ("Receipt known only from the operator", "운영사 기록에만 있는 영수증"),
        (
            "All amounts agree, but nobody except the operator has seen the receipt.",
            "금액은 모두 맞지만 운영사 말고는 영수증을 확인한 곳이 없습니다.",
        ),
        OPEN,
        ("MISSING_INDEPENDENT_OBSERVATION",),
        "MATCH",
        PAID,
        _not_observed,
    ),
    Case(
        "receipt-self-attested",
        ("Operator confirms its own receipt", "운영사가 자기 영수증을 직접 확인"),
        (
            "The only observation comes from the operator that reports the receipt.",
            "관측 기록이 영수증을 보고한 운영사 자신의 것뿐입니다.",
        ),
        OPEN,
        ("MISSING_INDEPENDENT_OBSERVATION",),
        "MATCH",
        PAID,
        _self_attested,
    ),
    Case(
        "receipt-pending",
        ("Receipt seen but not confirmed", "관측됐지만 확정 전인 영수증"),
        (
            "An independent observer sees the receipt, still pending.",
            "독립 관측자가 영수증을 봤지만 아직 대기 상태입니다.",
        ),
        OPEN,
        ("RECEIPT_NOT_CONFIRMED",),
        "MATCH",
        PAID,
        _pending,
    ),
    Case(
        "receipt-remainder",
        ("Receipt larger than what is owed", "지급할 금액보다 큰 영수증"),
        (
            "Both merchants are paid exactly. The receipt carries another 10 that no row explains.",
            "두 가맹점은 정확히 받았습니다. 영수증에는 어느 행으로도 설명되지 않는 10이 더 있습니다.",
        ),
        OPEN,
        ("RECEIPT_NOT_FULLY_ALLOCATED",),
        "MISMATCH",
        PAID,
        _remainder,
    ),
    Case(
        "wrong-batch-selected",
        ("Batch with no ledger rows", "원장 행이 하나도 없는 배치"),
        (
            "The check runs for batch-03, but every row belongs to batch-02. "
            "An empty comparison must not pass as a clean close.",
            "batch-03을 검사하는데 모든 행이 batch-02에 속합니다. "
            "비교할 것이 없는 상태를 정상 마감으로 처리하면 안 됩니다.",
        ),
        OPEN,
        ("EMPTY_BATCH", "RECEIPT_NOT_FULLY_ALLOCATED"),
        "MISMATCH",
        {},
        _wrong_batch,
    ),
]
