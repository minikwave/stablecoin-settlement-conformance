"""The runner reports what an implementation really did, including when it misbehaves."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import CORPUS, NODE, NODE_COMMAND, ROOT

from settlement_evidence import conformance
from settlement_evidence.contracts import CLOSE_V1, CLOSE_V2, evaluate, reordered
from settlement_evidence.core import InputError

V1_ONLY = [CLOSE_V1.schema]
V2_ONLY = [CLOSE_V2.schema]


class Fake:
    """An implementation made from a function that takes the input document."""

    kind, value, can_replay = "command", "fake", True

    def __init__(self, function):
        self.function = function

    def run(self, case_id, raw):
        try:
            return conformance.Outcome(report=self.function(json.loads(raw)))
        except InputError:
            return conformance.Outcome(rejected=True)


def python_command(code: str, timeout: float = 10.0) -> conformance.Command:
    return conformance.Command([sys.executable, "-c", code], timeout)


class Results(unittest.TestCase):
    def test_the_reference_agrees_with_itself(self):
        result = conformance.run(CORPUS, conformance.Reference())
        self.assertTrue(result.agrees_fully)
        total = result.summary()
        self.assertEqual(total["full"], total["reports"])
        self.assertEqual(total["rejected"], total["rejects"])
        self.assertEqual((total["false_clean"], total["false_alarm"]), (0, 0))

    def test_a_total_only_check_closes_what_must_stay_open(self):
        def total_only(doc):
            report = evaluate(doc)
            same = report["total_only_check"] == "MATCH"
            return {**report, "merchant_aware_check": "FIXTURE_MATCH" if same else "BLOCK"}

        schemas = V1_ONLY + V2_ONLY
        result = conformance.run(CORPUS, Fake(total_only), schemas)
        total = result.summary()
        self.assertFalse(result.agrees)
        self.assertEqual(total["false_clean"], total["total_only_false_clean"])
        self.assertEqual(total["must_not_close"], total["total_only_must_not_close"])
        self.assertGreater(total["false_clean"], total["must_not_close"] // 2)
        self.assertEqual(total["false_alarm"], 0)

    def test_blocking_everything_is_a_false_alarm(self):
        result = conformance.run(
            CORPUS, Fake(lambda doc: {**evaluate(doc), "merchant_aware_check": "BLOCK"}), V2_ONLY
        )
        total = result.summary()
        self.assertEqual(total["false_alarm"], total["must_close"])
        self.assertEqual(total["false_clean"], 0)
        self.assertFalse(result.agrees)

    def test_extra_fields_are_fine_for_core_but_not_for_full(self):
        result = conformance.run(CORPUS, Fake(lambda doc: {**evaluate(doc), "took_ms": 3}), V2_ONLY)
        self.assertTrue(result.agrees)
        self.assertFalse(result.agrees_fully)
        self.assertIn("some reports differ in other fields", conformance.as_text(result))

    def test_wrong_amounts_with_the_right_verdict_do_not_agree(self):
        def swapped(doc):
            report = evaluate(doc)
            for row in report["merchants"]:
                row["expected_minor"], row["allocated_minor"] = (
                    row["allocated_minor"],
                    row["expected_minor"],
                )
            return report

        result = conformance.run(CORPUS, Fake(swapped), V2_ONLY)
        self.assertEqual(result.summary()["verdict"], result.summary()["reports"])
        self.assertFalse(result.agrees)

    def test_depending_on_row_order_is_noticed(self):
        def first_row_first(doc):
            return {**evaluate(doc), "first": next(iter(doc["ledger"]), None)}

        result = conformance.run(CORPUS, Fake(first_row_first), V2_ONLY)
        self.assertEqual(result.summary()["replay"], 0)
        self.assertFalse(result.agrees)

    def test_accepting_an_invalid_input_does_not_agree(self):
        def never_rejects(doc):
            try:
                return evaluate(doc)
            except InputError:
                return {}

        total = conformance.run(CORPUS, Fake(never_rejects)).summary()
        self.assertEqual(total["rejected"], 0)
        self.assertEqual(total["full"], total["reports"])

    def test_every_report_case_with_several_rows_is_replayed(self):
        for case in CORPUS.cases:
            if not case.must_be_rejected:
                self.assertIsNotNone(reordered(case.contract, case.doc), case.id)


class Commands(unittest.TestCase):
    def outcome(self, code: str, timeout: float = 10.0) -> conformance.Outcome:
        return python_command(code, timeout).run("any", b"{}")

    def test_input_arrives_on_stdin(self):
        code = "import sys, json; print(json.dumps({'got': sys.stdin.read()}))"
        self.assertEqual(self.outcome(code).report, {"got": "{}"})

    def test_exit_code_65_is_a_rejection_and_others_are_failures(self):
        self.assertTrue(self.outcome("raise SystemExit(65)").rejected)
        for code in (1, 2, 101):
            outcome = self.outcome(f"raise SystemExit({code})")
            self.assertFalse(outcome.rejected)
            self.assertIn(f"exit code {code}", outcome.error)

    def test_failures_are_described(self):
        self.assertIn("ValueError: no", self.outcome("raise ValueError('no')").error)
        self.assertIn("not usable JSON", self.outcome("print('ok')").error)
        self.assertIn("not usable JSON", self.outcome("print('{\"a\": 1.5}')").error)
        self.assertIn("no answer", self.outcome("import time; time.sleep(30)", 0.3).error)
        missing = conformance.Command(["/no/such/program"]).run("any", b"{}")
        self.assertIn("cannot start", missing.error)

    def test_a_program_that_never_runs_gets_no_credit_for_rejections(self):
        command = conformance.Command([sys.executable, str(ROOT / "no-such-file.py")])
        total = conformance.run(CORPUS, command, V1_ONLY).summary()
        self.assertEqual((total["verdict"], total["rejected"]), (0, 0))

    def test_malformed_reports_are_failures_not_crashes(self):
        for answer in (
            {},
            [],
            1,
            "x",
            None,
            {"merchant_aware_check": 5, "reason_codes": [], "merchants": []},
            {"merchant_aware_check": "BLOCK"},
        ):
            with self.subTest(answer=answer):
                result = conformance.run(CORPUS, Fake(lambda doc, answer=answer: answer), V1_ONLY)
                self.assertEqual(result.summary()["core"], 0)
                self.assertTrue(conformance.as_text(result))
                self.assertTrue(conformance.as_markdown(result))


class Folder(unittest.TestCase):
    def test_reports_written_elsewhere(self):
        with tempfile.TemporaryDirectory() as folder:
            for case in CORPUS.cases:
                path = Path(folder) / f"{case.id}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                answer = {"rejected": True} if case.must_be_rejected else case.expected
                path.write_text(json.dumps(answer), "utf-8")
            result = conformance.run(CORPUS, conformance.ResultsFolder(Path(folder)))
            self.assertTrue(result.agrees_fully)
            self.assertEqual(result.summary()["replayable"], 0)

            (Path(folder) / "payout-close-v2" / "fees-netted.json").unlink()
            result = conformance.run(CORPUS, conformance.ResultsFolder(Path(folder)))
            self.assertFalse(result.agrees)
            self.assertIn("fees-netted: no result file", conformance.as_text(result))


class CommandLine(unittest.TestCase):
    def cli(self, *arguments: str, stdin: bytes = b"") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "settlement_evidence", *arguments],
            input=stdin,
            capture_output=True,
            cwd=ROOT,
            check=False,
        )

    def test_evaluate_writes_the_expected_report_byte_for_byte(self):
        for name in ("order-v1/partial-refund-gap", "payout-close-v1/swapped"):
            done = self.cli("evaluate", f"corpus/inputs/{name}.json")
            self.assertEqual(done.returncode, 0)
            self.assertEqual(done.stdout, (ROOT / f"corpus/expected/{name}.json").read_bytes())

    def test_the_v03_command_names_still_work(self):
        for command, name in (
            ("compare", "order-v1/partial-refund-gap"),
            ("compare-close", "payout-close-v1/correct"),
        ):
            self.assertEqual(self.cli(command, f"corpus/inputs/{name}.json").returncode, 0)

    def test_verify(self):
        source = "corpus/inputs/payout-close-v2/fees-netted.json"
        good = "corpus/expected/payout-close-v2/fees-netted.json"
        other = "corpus/expected/payout-close-v2/receipt-pending.json"
        self.assertEqual(self.cli("verify", source, good).returncode, 0)
        self.assertEqual(self.cli("verify", source, other).returncode, 1)
        # v0.3 stopped with a traceback on a number too large for JSON.
        done = self.cli("verify", source, "-", stdin=b'{"a": 1e999}')
        self.assertEqual(done.returncode, 65)
        self.assertNotIn(b"Traceback", done.stderr)

    def test_exit_codes(self):
        self.assertEqual(self.cli("evaluate", "-", stdin=b"{}").returncode, 65)
        self.assertEqual(self.cli("evaluate", "-", stdin=b"[1]").returncode, 65)
        self.assertEqual(self.cli("evaluate", "-", stdin=b'"\xff"').returncode, 65)
        self.assertEqual(self.cli("evaluate", "no-such-file.json").returncode, 2)
        self.assertEqual(self.cli("conformance", "--corpus", "docs").returncode, 2)
        self.assertEqual(self.cli("evaluate", "x.json", "--", "true").returncode, 2)

    def test_conformance_in_every_format(self):
        text = self.cli("conformance")
        self.assertEqual(text.returncode, 0)
        self.assertIn(b"AGREES with every expected report", text.stdout)
        as_json = self.cli("conformance", "--format", "json", "--require", "full")
        self.assertTrue(json.loads(as_json.stdout)["agrees"]["full"])
        self.assertIn(
            b"| Input | Expected | Actual |", self.cli("conformance", "--format", "markdown").stdout
        )

    def test_the_oracle_passes_through_its_own_command_line(self):
        done = self.cli(
            "conformance", "--contract", CLOSE_V1.schema, "--require", "full",
            "--", sys.executable, "-m", "settlement_evidence", "evaluate", "-",
        )  # fmt: skip
        self.assertEqual(done.returncode, 0, done.stdout.decode())

    def test_a_failing_implementation_gives_exit_code_1(self):
        done = self.cli(
            "conformance", "--contract", CLOSE_V1.schema, "--", sys.executable, "-c", ""
        )
        self.assertEqual(done.returncode, 1)
        self.assertIn(b"DOES NOT AGREE", done.stdout)


@unittest.skipIf(NODE is None, "Node.js is not installed")
class Node(unittest.TestCase):
    def test_the_node_implementation_agrees_fully(self):
        result = conformance.run(CORPUS, conformance.Command(NODE_COMMAND))
        self.assertTrue(result.agrees_fully, conformance.as_text(result))

    def test_both_implementations_agree_on_random_inputs(self):
        done = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools" / "cross_check.py"),
                "--count",
                "3000",
                "--seed",
                "42",
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout.decode()[-3000:] + done.stderr.decode())


if __name__ == "__main__":
    unittest.main()
