import copy
import unittest
from pathlib import Path

from settlement_evidence.core import InputError, decode, reconcile, verify
from settlement_evidence.demo import CASES, page

P = Path(__file__).resolve().parents[1] / "corpus" / "inputs" / "order-v1"


def fixture(n="partial-refund-gap"):
    return decode((P / (n + ".json")).read_bytes())


def result(d):
    return reconcile(d)["orders"][0]


class Tests(unittest.TestCase):
    def test_gap(self):
        a = result(fixture())
        self.assertEqual(
            (a["expected_minor"], a["observed_minor"], a["difference_minor"], a["status"]),
            ("16700", "14000", "2700", "DIFFERENCE"),
        )

    def test_delay_duplicate(self):
        r = reconcile(fixture("duplicate-refund-delayed-payout"))
        self.assertEqual(r["orders"][0]["status"], "ARITHMETIC_MATCH")
        self.assertEqual(r["exact_duplicates_ignored"], 1)

    def test_missing_id(self):
        self.assertIn("MISSING_SOURCE_ID", result(fixture("missing-identity"))["reasons"])

    def test_anchor_not_deposit(self):
        a = result(fixture("anchor-is-not-deposit"))
        self.assertEqual(a["fixture_anchor_status"], "PRESENT_UNVERIFIED")
        self.assertEqual(a["payout_status"], "NO_STATEMENT")
        self.assertEqual(a["status"], "REVIEW")

    def test_scale(self):
        self.assertEqual(result(fixture("usdc-exact-units"))["expected_display"], "1.214566")

    def test_fx_hold(self):
        self.assertIn("ASSET_OR_SCALE_MISMATCH", result(fixture("fx-not-implicit"))["reasons"])

    def test_order_invariance(self):
        d = fixture()
        r = reconcile(d)
        d["records"].reverse()
        self.assertEqual(r, reconcile(d))

    def test_replay(self):
        d = fixture()
        self.assertTrue(verify(d, reconcile(d)))

    def test_tamper(self):
        d = fixture()
        r = reconcile(d)
        r["orders"][0]["difference_minor"] = "0"
        self.assertFalse(verify(d, r))

    def test_conflicting_duplicate(self):
        d = fixture()
        e = copy.deepcopy(d["records"][1])
        e["amount_minor"] = "100"
        d["records"].append(e)
        self.assertIn("CONFLICTING_RECORD", result(d)["reasons"])

    def test_unmatched(self):
        d = fixture()
        d["records"][0]["order_ref"] = "unknown"
        self.assertEqual(result(d)["status"], "REVIEW")

    def test_no_order_reference(self):
        d = fixture()
        d["records"][0]["order_ref"] = None
        self.assertEqual(result(d)["status"], "REVIEW")

    def test_duplicate_payout(self):
        d = fixture()
        d["records"].append(copy.deepcopy(d["records"][3]))
        self.assertEqual(result(d)["observed_minor"], "14000")

    def test_multiple_charge(self):
        d = fixture()
        e = copy.deepcopy(d["records"][0])
        e["id"] = "else"
        d["records"].append(e)
        self.assertIn("MULTIPLE_CHARGES", result(d)["reasons"])

    def test_overrefund(self):
        d = fixture()
        d["records"][1]["amount_minor"] = "100000"
        self.assertIn("ADJUSTMENTS_EXCEED_CHARGE", result(d)["reasons"])

    def test_invalid_source(self):
        d = fixture()
        d["records"][3]["source"] = "order_ledger"
        with self.assertRaises(InputError):
            reconcile(d)

    def test_fixture_amount_invalid(self):
        d = fixture()
        d["records"][4]["amount_minor"] = "1"
        with self.assertRaises(InputError):
            reconcile(d)

    def test_bad_numbers(self):
        for val in ["1.25", "001", "-1", "1e3", 1, 1.2, True, "", "1" * 39]:
            d = fixture()
            d["records"][0]["amount_minor"] = val
            with self.subTest(val=val), self.assertRaises(InputError):
                reconcile(d)

    def test_duplicate_keys(self):
        with self.assertRaises(InputError):
            decode(b'{"a":1,"a":2}')

    def test_scale_boolean(self):
        d = fixture()
        d["orders"][0]["scale"] = True
        with self.assertRaises(InputError):
            reconcile(d)

    def test_missing_field(self):
        d = fixture()
        del d["records"][0]["id"]
        with self.assertRaises(InputError):
            reconcile(d)

    def test_no_authorization(self):
        for r in CASES.values():
            self.assertFalse(r["payment_authorization"])
            self.assertTrue(all(x["finality"] == "NOT_ESTABLISHED" for x in r["orders"]))

    def test_cross_order_collision(self):
        d = fixture()
        o = copy.deepcopy(d["orders"][0])
        o["id"] = "other"
        d["orders"].append(o)
        e = copy.deepcopy(d["records"][3])
        e["order_ref"] = "other"
        d["records"].append(e)
        self.assertTrue(all(x["status"] == "REVIEW" for x in reconcile(d)["orders"]))

    def test_large_exact_numbers(self):
        d = fixture()
        d["records"][0]["amount_minor"] = "900719925474099312345678"
        self.assertEqual(result(d)["expected_minor"], "900719925474099312342378")

    def test_anchor_without_receipt(self):
        d = fixture()
        d["records"] = [e for e in d["records"] if e["kind"] != "receipt"]
        self.assertIn("ANCHOR_WITHOUT_RECEIPT", result(d)["reasons"])

    def test_duplicate_order(self):
        d = fixture()
        d["orders"] += copy.deepcopy(d["orders"])
        with self.assertRaises(InputError):
            reconcile(d)

    def test_demo(self):
        self.assertEqual(len(CASES), 6)
        self.assertIn("2700", page().decode())
        self.assertIn("1.214566", page().decode())
        self.assertNotIn("<form", page().decode())
