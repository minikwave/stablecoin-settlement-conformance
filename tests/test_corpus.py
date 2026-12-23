"""The corpus is complete, unchanged, and the oracle gives the answers written for it."""

import json
import shutil
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from _support import CORPUS, CORPUS_DIR, ROOT, tools_on_path

from settlement_evidence import __version__, corpus
from settlement_evidence.contracts import CLOSE_V2, ORDER, core_fields, evaluate, verdict
from settlement_evidence.core import InputError, decode
from settlement_evidence.payout_close_v2 import EFFECTS

with tools_on_path():
    import build_corpus
    import mutation_check

# SHA-256 prefixes of the nine v0.3 inputs. A released input never changes: new behaviour, new file.
V03_INPUTS = {
    "order-v1/anchor-is-not-deposit": "c93a07da57a52da9",
    "order-v1/duplicate-refund-delayed-payout": "f8728cc1e6ca083f",
    "order-v1/fx-not-implicit": "d40d7308c5050814",
    "order-v1/missing-identity": "7eca851584d80564",
    "order-v1/partial-refund-gap": "f5a9a66023f8225f",
    "order-v1/usdc-exact-units": "3009d89cc7bc94fe",
    "payout-close-v1/correct": "b5a71d5e246c1c08",
    "payout-close-v1/missing": "ad2c277aab27b7d3",
    "payout-close-v1/swapped": "b12a929f9b7b26b5",
}


class Files(unittest.TestCase):
    def test_generated_files_are_up_to_date(self):
        for path, text in build_corpus.build().items():
            self.assertEqual(path.read_text("utf-8"), text, f"run tools/build_corpus.py: {path}")

    def test_every_file_is_listed_and_every_listed_file_exists(self):
        manifest = json.loads((CORPUS_DIR / "manifest.json").read_text("utf-8"))
        listed = {
            entry[key]
            for entry in manifest["cases"]
            for key in ("input", "expected")
            if key in entry
        }
        found = {
            path.relative_to(CORPUS_DIR).as_posix()
            for folder in ("inputs", "expected")
            for path in (CORPUS_DIR / folder).rglob("*.json")
        }
        self.assertEqual(listed, found)

    def test_case_ids_are_unique(self):
        ids = [case.id for case in CORPUS.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_versions_agree(self):
        self.assertEqual(CORPUS.version, __version__)

    def test_v03_inputs_are_unchanged(self):
        manifest = json.loads((CORPUS_DIR / "manifest.json").read_text("utf-8"))
        hashes = {entry["id"]: entry["input_sha256"] for entry in manifest["cases"]}
        for case_id, prefix in V03_INPUTS.items():
            self.assertTrue(hashes[case_id].startswith(prefix), case_id)

    def test_a_changed_file_is_noticed(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "corpus"
            shutil.copytree(CORPUS_DIR, copy)
            corpus.load(copy)
            target = copy / "inputs" / "payout-close-v1" / "correct.json"
            target.write_bytes(target.read_bytes().replace(b"90000000", b"90000001"))
            with self.assertRaisesRegex(corpus.CorpusError, "correct.json differs"):
                corpus.load(copy)

    def test_a_missing_corpus_is_explained(self):
        with self.assertRaises(corpus.CorpusError):
            corpus.load(ROOT / "docs")


class Labels(unittest.TestCase):
    """The labels are written separately, the expected reports come from the oracle."""

    def test_order_labels(self):
        for case in CORPUS.of(ORDER):
            with self.subTest(case.id):
                self.assertEqual(verdict(ORDER, case.expected), case.label["verdict"])
                got = {
                    order["order_id"]: {
                        key: order[key] for key in ("reasons", "expected_minor", "observed_minor")
                    }
                    for order in case.expected["orders"]
                }
                self.assertEqual(got, case.label["orders"])

    def test_close_labels(self):
        for case in CORPUS.cases:
            if case.contract is ORDER or case.must_be_rejected:
                continue
            with self.subTest(case.id):
                core = core_fields(case.contract, case.expected)
                self.assertEqual(core["verdict"], case.label["verdict"])
                self.assertEqual(core["reason_codes"], case.label["reason_codes"])
                self.assertEqual(case.expected["total_only_check"], case.label["total_only_check"])
                merchants = {row.pop("merchant_ref"): row for row in core["merchants"]}
                self.assertEqual(merchants, case.label["merchants"])

    def test_rejected_inputs_are_refused(self):
        for case in CORPUS.cases:
            if case.must_be_rejected:
                with self.subTest(case.id), self.assertRaises(InputError):
                    evaluate(decode(case.raw))

    def test_everything_is_marked_synthetic(self):
        for case in CORPUS.cases:
            if not case.must_be_rejected:
                self.assertIs(case.doc["synthetic"], True, case.id)


class ReasonCodes(unittest.TestCase):
    def setUp(self):
        registry = json.loads((CORPUS_DIR / "reason-codes.json").read_text("utf-8"))
        self.codes = {entry["code"]: entry for entry in registry["codes"]}

    def test_the_registry_is_sorted_and_free_of_repeats(self):
        registry = json.loads((CORPUS_DIR / "reason-codes.json").read_text("utf-8"))
        names = [entry["code"] for entry in registry["codes"]]
        self.assertEqual(names, sorted(set(names)))

    def test_effects_match_the_oracle(self):
        listed = {
            code: entry["effects"][CLOSE_V2.schema]
            for code, entry in self.codes.items()
            if CLOSE_V2.schema in entry["effects"]
        }
        self.assertEqual(listed, EFFECTS)

    def test_every_v2_reason_occurs_with_every_subject(self):
        wanted = {
            (code, subject)
            for code, entry in self.codes.items()
            if CLOSE_V2.schema in entry["effects"]
            for subject in entry["subjects"]
        }
        found = {
            (finding["code"], finding["subject"])
            for case in CORPUS.of(CLOSE_V2)
            for finding in case.expected["findings"]
        }
        self.assertEqual(found, wanted)

    def test_every_reason_of_every_report_is_registered(self):
        used = defaultdict(set)
        for case in CORPUS.cases:
            if case.must_be_rejected:
                continue
            report = case.expected
            used[case.contract.schema].update(report.get("reason_codes", []))
            for order in report.get("orders", []):
                used[case.contract.schema].update(order["reasons"])
            for record in report.get("unresolved_records", []):
                used[case.contract.schema].add(record["reason"])
        for schema, codes in used.items():
            for code in codes:
                self.assertIn(schema, self.codes[code]["effects"], code)


class Strength(unittest.TestCase):
    def test_typical_mistakes_change_a_core_result(self):
        cases = CORPUS.of(CLOSE_V2)
        for name, (old, new) in mutation_check.MISTAKES.items():
            with self.subTest(name):
                in_core, _ = mutation_check.objections(mutation_check.mistaken(old, new), cases)
                self.assertTrue(in_core, "no case notices this mistake")


if __name__ == "__main__":
    unittest.main()
