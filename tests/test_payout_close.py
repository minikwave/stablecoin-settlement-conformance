import copy
import json
import unittest
from pathlib import Path

from settlement_evidence.core import InputError
from settlement_evidence.payout_close import compare_close

ROOT = Path(__file__).resolve().parents[1] / "corpus" / "inputs" / "payout-close-v1"


def fixture(n):
    return json.loads((ROOT / (n + ".json")).read_text())


class PayoutClose(unittest.TestCase):
    def test_same_receipt_different_outcome(self):
        a, b = fixture("correct"), fixture("swapped")
        self.assertEqual(a["receipt"], b["receipt"])
        ca, cb = compare_close(a), compare_close(b)
        self.assertEqual(ca["total_only_check"], "MATCH")
        self.assertEqual(cb["total_only_check"], "MATCH")
        self.assertEqual(ca["merchant_aware_check"], "FIXTURE_MATCH")
        self.assertEqual(cb["merchant_aware_check"], "BLOCK")
        self.assertIn("MERCHANT_ALLOCATION_MISMATCH", cb["reason_codes"])

    def test_missing_inconclusive(self):
        r = compare_close(fixture("missing"))
        self.assertEqual(r["total_only_check"], "MATCH")
        self.assertEqual(r["merchant_aware_check"], "INCONCLUSIVE")

    def test_no_payment_authorization(self):
        for n in ("correct", "swapped", "missing"):
            r = compare_close(fixture(n))
            self.assertFalse(r["production_authorization"])
            self.assertEqual(r["receipt_authentication"], "NOT_PERFORMED")

    def test_reordering_deterministic(self):
        d = fixture("correct")
        r = compare_close(d)
        d["merchant_ledger"].reverse()
        d["allocation"].reverse()
        self.assertEqual(r, compare_close(d))

    def test_wrong_receipt_blocks(self):
        d = fixture("correct")
        d["allocation"][0]["receipt_ref"] = "other"
        self.assertEqual(compare_close(d)["merchant_aware_check"], "BLOCK")

    def test_duplicate_alloc_rejected(self):
        d = fixture("correct")
        d["allocation"].append(copy.deepcopy(d["allocation"][0]))
        self.assertRaises(InputError, compare_close, d)

    def test_live_flag_rejected(self):
        d = fixture("correct")
        d["synthetic"] = False
        self.assertRaises(InputError, compare_close, d)

    def test_total_mismatch(self):
        d = fixture("correct")
        d["receipt"]["amount_minor"] = "189000000"
        r = compare_close(d)
        self.assertEqual(r["total_only_check"], "MISMATCH")
        self.assertEqual(r["merchant_aware_check"], "BLOCK")
