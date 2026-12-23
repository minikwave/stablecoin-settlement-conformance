"""Titles and separately written labels for the nine inputs that came with v0.3.

The input files themselves are kept byte for byte and are not generated.
"""

from __future__ import annotations

ORDER_CASES = {
    "partial-refund-gap": {
        "title": (
            "Payout smaller than sale minus refund and fee",
            "판매에서 환불과 수수료를 뺀 금액보다 적은 지급",
        ),
        "story": (
            "Sold for 20,000, refunded 3,000, fee 300. The payout is 14,000 instead of 16,700.",
            "20,000에 팔고 3,000을 환불했으며 수수료는 300입니다. 16,700을 받아야 하는데 14,000을 받았습니다.",
        ),
        "verdict": "DIFFERENCE",
        "orders": {"a": (("PAYOUT_DIFFERENCE",), "16700", "14000")},
    },
    "duplicate-refund-delayed-payout": {
        "title": (
            "Repeated refund row and a second payout",
            "반복된 환불 행과 뒤늦은 두 번째 지급",
        ),
        "story": (
            "The refund is exported twice and counted once. A second payout of 2,700 closes the gap.",
            "환불이 두 번 내보내져 한 번만 셌습니다. 두 번째 지급 2,700으로 금액이 맞습니다.",
        ),
        "verdict": "ARITHMETIC_MATCH",
        "orders": {"b": (("EXACT_DUPLICATE_IGNORED",), "16700", "16700")},
    },
    "missing-identity": {
        "title": ("Payout record without an ID", "식별자가 없는 지급 기록"),
        "story": (
            "The amount is right, but a payout without an ID cannot be counted.",
            "금액은 맞지만 식별자가 없는 지급은 셀 수 없습니다.",
        ),
        "verdict": "REVIEW",
        "orders": {
            "c": (
                (
                    "MISSING_PAYOUT_STATEMENT",
                    "MISSING_SOURCE_ID",
                    "NO_FIXTURE_RECEIPT",
                    "UNRESOLVED_INPUT_RECORDS",
                ),
                "16700",
                "0",
            )
        },
    },
    "anchor-is-not-deposit": {
        "title": ("Receipt and anchor, but no payout", "영수증과 앵커는 있지만 지급이 없음"),
        "story": (
            "An anchored receipt shows that something was recorded. It does not show a deposit.",
            "앵커된 영수증은 기록이 있었다는 뜻입니다. 입금을 보여 주지는 않습니다.",
        ),
        "verdict": "REVIEW",
        "orders": {"d": (("MISSING_PAYOUT_STATEMENT",), "1000", "0")},
    },
    "usdc-exact-units": {
        "title": ("Six-decimal amounts, exact to the unit", "소수 6자리 금액을 최소 단위까지 계산"),
        "story": (
            "1.234567 minus 0.000001 minus 0.02 is paid as exactly 1.214566.",
            "1.234567에서 0.000001과 0.02를 뺀 1.214566이 정확히 지급됐습니다.",
        ),
        "verdict": "ARITHMETIC_MATCH",
        "orders": {"e": (("NO_FIXTURE_RECEIPT",), "1214566", "1214566")},
    },
    "fx-not-implicit": {
        "title": ("Sale in JPY, payout in USDC", "판매는 JPY, 지급은 USDC"),
        "story": (
            "No exchange rate is supplied, so the two are not compared.",
            "환율이 주어지지 않아 두 금액을 비교하지 않습니다.",
        ),
        "verdict": "REVIEW",
        "orders": {
            "f": (
                ("ASSET_OR_SCALE_MISMATCH", "MISSING_PAYOUT_STATEMENT", "NO_FIXTURE_RECEIPT"),
                "20000",
                "0",
            )
        },
    },
}

_A, _B = "merchant-A", "merchant-B"

CLOSE_V1_CASES = {
    "correct": {
        "title": ("Correct allocation", "올바른 배분"),
        "story": (
            "Merchant A receives 90 and merchant B receives 100, as the ledger says.",
            "원장대로 가맹점 A가 90, 가맹점 B가 100을 받습니다.",
        ),
        "verdict": "FIXTURE_MATCH",
        "reason_codes": (),
        "total_only": "MATCH",
        "merchants": {_A: ("90000000", "90000000"), _B: ("100000000", "100000000")},
    },
    "swapped": {
        "title": ("Swapped allocation", "뒤바뀐 배분"),
        "story": (
            "Merchant A receives 100 and merchant B receives 90. The total is still 190.",
            "가맹점 A가 100, 가맹점 B가 90을 받습니다. 합계는 여전히 190입니다.",
        ),
        "verdict": "BLOCK",
        "reason_codes": ("MERCHANT_ALLOCATION_MISMATCH",),
        "total_only": "MATCH",
        "merchants": {_A: ("90000000", "100000000"), _B: ("100000000", "90000000")},
    },
    "missing": {
        "title": ("Missing allocation", "배분 기록 없음"),
        "story": (
            "The receipt equals the ledger total, and nothing shows who was paid.",
            "영수증은 원장 합계와 같지만 누가 받았는지 보여 주는 기록이 없습니다.",
        ),
        "verdict": "INCONCLUSIVE",
        "reason_codes": ("MISSING_MERCHANT_ALLOCATION",),
        "total_only": "MATCH",
        "merchants": {_A: ("90000000", None), _B: ("100000000", None)},
    },
}
