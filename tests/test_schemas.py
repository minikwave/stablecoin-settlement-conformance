"""The JSON Schemas describe the same documents that the oracle accepts and writes.

Needs the jsonschema package: pip install -e ".[dev]". Without it these tests are skipped, and
`make check` refuses to run.
"""

import json
import unittest
from random import Random

from _support import CORPUS, CORPUS_DIR, tools_on_path

from settlement_evidence import conformance
from settlement_evidence.contracts import CLOSE_V1, CLOSE_V2, ORDER, evaluate
from settlement_evidence.core import InputError

with tools_on_path():
    import random_inputs

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None

INPUT_AND_REPORT = {
    ORDER.schema: ("settlement-evidence.v1", "settlement-evidence-report.v1"),
    CLOSE_V1.schema: ("payout-close-fixture.v1", "payout-close-report.v1"),
    CLOSE_V2.schema: ("payout-close-fixture.v2", "payout-close-report.v2"),
}
# A schema cannot say that a key must be unique among rows. The oracle checks these two.
BEYOND_SCHEMA = {
    "rejected/order-v1/repeated-order-id",
    "rejected/payout-close-v1/repeated-merchant-row",
}


@unittest.skipIf(Draft202012Validator is None, "jsonschema is not installed")
class Schemas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas = {}
        for path in sorted((CORPUS_DIR / "schemas").glob("*.schema.json")):
            schema = json.loads(path.read_text("utf-8"))
            Draft202012Validator.check_schema(schema)
            cls.schemas[path.name.removesuffix(".schema.json")] = Draft202012Validator(schema)

    def problems(self, name, value):
        return [error.message[:200] for error in self.schemas[name].iter_errors(value)]

    def test_inputs_and_reports(self):
        for case in CORPUS.cases:
            input_name, report_name = INPUT_AND_REPORT[case.contract.schema]
            with self.subTest(case.id):
                if case.must_be_rejected:
                    accepted = not self.problems(input_name, json.loads(case.raw))
                    self.assertEqual(accepted, case.id in BEYOND_SCHEMA)
                else:
                    self.assertEqual(self.problems(input_name, case.doc), [])
                    self.assertEqual(self.problems(report_name, case.expected), [])

    def test_manifest_and_registry(self):
        for name, file in (
            ("conformance-manifest.v1", "manifest.json"),
            ("reason-code-registry.v1", "reason-codes.json"),
        ):
            value = json.loads((CORPUS_DIR / file).read_text("utf-8"))
            self.assertEqual(self.problems(name, value), [])

    def test_results(self):
        result = conformance.run(CORPUS, conformance.Reference())
        self.assertEqual(self.problems("conformance-result.v1", result.as_dict()), [])

    def test_schema_and_oracle_accept_the_same_random_inputs(self):
        rng = Random(5)
        accepted = refused = 0
        for _ in range(4_000):
            doc = random_inputs.document(rng)
            if rng.random() < 0.6:
                doc = random_inputs.broken(rng, doc)
            input_name, report_name = INPUT_AND_REPORT.get(str(doc.get("schema")), (None, None))
            if input_name is None:
                continue
            valid = self.schemas[input_name].is_valid(doc)
            try:
                report = evaluate(doc)
            except InputError:
                refused += 1
                if valid:
                    self.assertTrue(repeats_a_key(doc), json.dumps(doc))
                continue
            accepted += 1
            self.assertTrue(valid, json.dumps(doc))
            self.assertEqual(self.problems(report_name, report), [])
        self.assertGreater(accepted, 1_000)
        self.assertGreater(refused, 1_000)


def repeats_a_key(doc) -> bool:
    rows = [
        [row["id"] for row in doc.get("orders", [])],
        [row["merchant_ref"] for row in doc.get("merchant_ledger", [])],
        [row["merchant_ref"] for row in doc.get("allocation") or []],
    ]
    return any(len(set(keys)) < len(keys) for keys in rows)


if __name__ == "__main__":
    unittest.main()
