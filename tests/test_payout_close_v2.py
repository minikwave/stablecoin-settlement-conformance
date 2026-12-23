"""Rules of payout close v2 that have to hold for any input, not only for the corpus."""

import copy
import unittest
from random import Random

from _support import case, tools_on_path

from settlement_evidence.core import InputError
from settlement_evidence.payout_close_v2 import EFFECTS, compare_close_v2

with tools_on_path():
    from random_inputs import CLOSE_MUTATIONS, consistent_close


def story(rng: Random, faults: int):
    doc = consistent_close(rng)
    for _ in range(faults):
        rng.choice(CLOSE_MUTATIONS)(rng, doc)
    return doc


class ForAnyInput(unittest.TestCase):
    def setUp(self):
        rng = Random(7)
        self.docs = [story(rng, faults) for faults in (0, 1, 2, 3) for _ in range(500)]

    def test_a_consistent_story_always_closes(self):
        for doc in self.docs[:500]:
            report = compare_close_v2(doc)
            self.assertEqual(report["merchant_aware_check"], "FIXTURE_MATCH")
            self.assertEqual(report["total_only_check"], "MATCH")
            self.assertEqual(report["reason_codes"], [])

    def test_a_match_leaves_nothing_open(self):
        matches = 0
        for doc in self.docs:
            report = compare_close_v2(doc)
            if report["merchant_aware_check"] != "FIXTURE_MATCH":
                continue
            matches += 1
            self.assertTrue(report["merchants"])
            self.assertEqual({row["difference_minor"] for row in report["merchants"]}, {"0"})
            self.assertEqual({row["unallocated_minor"] for row in report["receipts"]}, {"0"})
            self.assertEqual({row["observation"] for row in report["receipts"]}, {"CONFIRMED"})
            self.assertEqual(report["total_only_check"], "MATCH")
        self.assertGreater(matches, 500)

    def test_the_verdict_follows_from_the_reasons(self):
        seen = set()
        for doc in self.docs:
            report = compare_close_v2(doc)
            effects = {EFFECTS[code] for code in report["reason_codes"]}
            expected = (
                "BLOCK"
                if "block" in effects
                else "INCONCLUSIVE"
                if "inconclusive" in effects
                else "FIXTURE_MATCH"
            )
            self.assertEqual(report["merchant_aware_check"], expected)
            self.assertEqual(
                report["reason_codes"], sorted({found["code"] for found in report["findings"]})
            )
            seen.update(report["reason_codes"])
        self.assertEqual(seen, set(EFFECTS), "the random stories no longer reach every reason")

    def test_row_order_never_matters(self):
        rng = Random(11)
        for doc in self.docs:
            shuffled = copy.deepcopy(doc)
            for name in ("receipts", "observations", "ledger", "payouts"):
                rng.shuffle(shuffled[name])
            self.assertEqual(compare_close_v2(doc), compare_close_v2(shuffled))

    def test_the_input_is_left_untouched(self):
        for doc in self.docs[::20]:
            before = copy.deepcopy(doc)
            compare_close_v2(doc)
            self.assertEqual(doc, before)

    def test_repeating_a_row_changes_only_the_count(self):
        rng = Random(13)
        for doc in self.docs[:500]:
            before = compare_close_v2(doc)
            name = rng.choice(["receipts", "ledger", "payouts"])
            if not doc[name]:
                continue
            doc[name].append(copy.deepcopy(rng.choice(doc[name])))
            after = compare_close_v2(doc)
            self.assertEqual(after["exact_duplicates_ignored"], 1)
            self.assertEqual(after["reason_codes"], ["EXACT_DUPLICATE_IGNORED"])
            for key in ("merchant_aware_check", "merchants", "receipts", "receipt_total_minor"):
                self.assertEqual(after[key], before[key])

    def test_rows_of_other_batches_are_ignored(self):
        rng = Random(17)
        for doc in self.docs[:500]:
            before = compare_close_v2(doc)
            for name in ("ledger", "payouts"):
                if doc[name]:
                    other = {**rng.choice(doc[name]), "batch_ref": "batch-09", "source_id": "other"}
                    doc[name] += [other, {**other, "source_id": None}]
            self.assertEqual(compare_close_v2(doc), before)


class SingleRules(unittest.TestCase):
    def setUp(self):
        self.doc = case("payout-close-v2/one-receipt-all-agree").doc

    def test_nothing_is_ever_authorized(self):
        report = compare_close_v2(self.doc)
        self.assertIs(report["production_authorization"], False)
        self.assertEqual(report["receipt_authentication"], "NOT_PERFORMED")

    def test_amounts_are_exact_at_the_largest_size(self):
        big = 10**38 - 1
        for row in (self.doc["receipts"][0], self.doc["observations"][0]):
            row["amount_minor"] = str(big)
        self.doc["ledger"] = [{**self.doc["ledger"][0], "amount_minor": str(big)}]
        self.doc["payouts"] = [{**self.doc["payouts"][0], "amount_minor": str(big)}]
        self.assertEqual(compare_close_v2(self.doc)["merchant_aware_check"], "FIXTURE_MATCH")
        self.doc["payouts"][0]["amount_minor"] = str(big - 1)
        report = compare_close_v2(self.doc)
        self.assertEqual(report["merchants"][0]["difference_minor"], "1")
        self.assertEqual(report["merchant_aware_check"], "BLOCK")

    def test_a_conflict_hides_the_amounts_it_touches_and_no_others(self):
        self.doc["payouts"].append({**self.doc["payouts"][0], "amount_minor": "1"})
        report = compare_close_v2(self.doc)
        paid = {row["merchant_ref"]: row["allocated_minor"] for row in report["merchants"]}
        self.assertEqual(paid, {"merchant-A": None, "merchant-B": "100000000"})
        self.assertIsNone(report["receipts"][0]["allocated_minor"])
        self.assertEqual(report["reason_codes"], ["CONFLICTING_RECORD"])

    def test_limits(self):
        row = self.doc["ledger"][0]
        self.doc["ledger"] = [{**row, "source_id": f"s{n}"} for n in range(10_000)]
        compare_close_v2(self.doc)
        self.doc["ledger"].append(row)
        with self.assertRaises(InputError):
            compare_close_v2(self.doc)

    def test_real_network_names_are_refused(self):
        for name in ("eip155:8453", "base", "paychain-testnet", "Paychain-fixture", "-fixture"):
            self.doc["close"]["network_ref"] = name
            with self.subTest(name), self.assertRaises(InputError):
                compare_close_v2(self.doc)


if __name__ == "__main__":
    unittest.main()
