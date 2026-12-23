"""Every word the demo page shows that does not come from the corpus, in both languages."""

from __future__ import annotations

ENGLISH = {
    "lang": "en",
    "path": "/",
    "other_path": "/ko",
    "other_lang": "ko",
    "other_name": "한국어",
    "name": "Settlement conformance lab",
    "description": "Synthetic payout batches that balance in total and still pay a merchant wrongly.",
    "headline": "The total matches. Does every payout?",
    "lede": "One receipt of 190 USDC pays two merchants. A check that compares only totals passes all "
    "three payouts below. One of them may be closed.",
    "notice": "Every record here is synthetic. There is no wallet, chain connection, upload or payment.",
    "owed": "Owed",
    "receipt": "Receipt",
    "correct": "Correct",
    "swapped": "Swapped",
    "missing": "No record",
    "unknown": "unknown",
    "totals_only": "Totals only",
    "each_merchant": "Each merchant",
    "equal": "Equal",
    "states_heading": "Four results, kept apart",
    "states": {
        "match": (
            "Synthetic match",
            "The synthetic records agree. This is never a permission to pay.",
        ),
        "difference": ("Difference", "The records are complete and the amounts differ."),
        "blocked": ("Blocked", "The records contradict each other. Do not close."),
        "open": ("Unclear", "The records are not enough to tell. Do not close yet."),
    },
    "corpus_heading": "{total} payout batches to test against",
    "corpus_lede": "Of the {unclean} batches that must not be closed, a total-only check passes "
    "{missed}. The cases were chosen to show how that happens, so this is a count, not a rate you "
    "would meet in practice.",
    "groups": {
        "blocked": "Blocked: the records contradict each other",
        "open": "Unclear: the records are not enough to tell",
        "match": "Synthetic match: nothing stands in the way",
    },
    "total_only": {
        "MATCH": "Passes a total-only check",
        "MISMATCH": "Totals differ as well",
        "NOT_COMPARABLE": "No total to compare",
    },
    "orders_heading": "Single orders",
    "orders_lede": "The simpler question underneath: is the payout equal to the sale minus refunds "
    "and fees?",
    "merchant": "Merchant",
    "order": "Order",
    "paid": "Paid",
    "difference": "Difference",
    "check_first": "Check first:",
    "input": "Input",
    "report": "Expected report",
    "limits_heading": "What a match does not tell you",
    "limits": "A synthetic match means that made-up records agree. Whether a receipt is genuine, a "
    "chain is final or money has arrived has to be established elsewhere.",
    "all_results": "All results as JSON",
    "manifest": "Corpus manifest",
    "source": "Source code",
}

KOREAN = {
    "lang": "ko",
    "path": "/ko",
    "other_path": "/",
    "other_lang": "en",
    "other_name": "English",
    "name": "정산 적합성 실험실",
    "description": "합계는 맞지만 가맹점 지급이 틀린 합성 정산 배치 모음입니다.",
    "headline": "합계는 맞습니다. 가맹점마다 맞을까요?",
    "lede": "영수증 한 건 190 USDC로 가맹점 두 곳에 지급합니다. 합계만 비교하면 아래 세 가지가 모두 "
    "통과합니다. 마감해도 되는 것은 하나입니다.",
    "notice": "화면의 기록은 모두 합성 데이터입니다. 지갑, 체인 연결, 업로드, 결제 기능은 없습니다.",
    "owed": "받을 금액",
    "receipt": "영수증",
    "correct": "정상",
    "swapped": "뒤바뀜",
    "missing": "기록 없음",
    "unknown": "모름",
    "totals_only": "합계만 비교",
    "each_merchant": "가맹점별 비교",
    "equal": "같음",
    "states_heading": "서로 섞지 않는 네 가지 결과",
    "states": {
        "match": ("합성 일치", "합성 기록끼리 맞습니다. 지급 승인으로 쓰지 않습니다."),
        "difference": ("차액", "기록은 모두 있고 금액이 다릅니다."),
        "blocked": ("차단", "기록이 서로 어긋납니다. 마감하지 않습니다."),
        "open": ("미확인", "판단할 기록이 모자랍니다. 아직 마감하지 않습니다."),
    },
    "corpus_heading": "시험용 정산 배치 {total}건",
    "corpus_lede": "마감하면 안 되는 배치 {unclean}건 가운데 {missed}건이 합계 비교를 통과합니다. "
    "이런 일이 생기는 상황을 골라 만든 사례이므로 실제 발생률이 아닌 건수로 봐 주십시오.",
    "groups": {
        "blocked": "차단: 기록이 서로 어긋남",
        "open": "미확인: 판단할 기록이 모자람",
        "match": "합성 일치: 마감을 막는 문제가 없음",
    },
    "total_only": {
        "MATCH": "합계 비교는 통과",
        "MISMATCH": "합계도 다름",
        "NOT_COMPARABLE": "합계를 낼 수 없음",
    },
    "orders_heading": "주문 한 건씩 비교",
    "orders_lede": "바탕이 되는 더 단순한 질문입니다. 지급액이 판매액에서 환불과 수수료를 뺀 금액과 같은지 봅니다.",
    "merchant": "가맹점",
    "order": "주문",
    "paid": "지급액",
    "difference": "차액",
    "check_first": "먼저 확인할 것:",
    "input": "입력",
    "report": "기대 보고서",
    "limits_heading": "일치가 알려 주는 범위",
    "limits": "합성 일치는 만들어 낸 기록끼리 맞는다는 뜻입니다. 영수증의 진위, 체인 확정, 실제 입금은 "
    "다른 절차로 확인합니다.",
    "all_results": "전체 결과 JSON",
    "manifest": "코퍼스 목록",
    "source": "소스 코드",
}
