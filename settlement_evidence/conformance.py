"""Run an implementation over the corpus and compare what it says with the expected reports.

The implementation can be anything: a command that reads one input on stdin and writes one report on
stdout, or a folder of reports produced elsewhere, for example by a SQL job. docs/CONFORMANCE.md
describes both.
"""

from __future__ import annotations

import json
import platform
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from . import __version__
from .contracts import ORDER, core_fields, evaluate, reordered, verdict
from .core import InputError, canonical, decode, same_report
from .corpus import Case, Corpus

RESULT_SCHEMA = "conformance-result/v1"
REJECTED_EXIT_CODE = 65  # EX_DATAERR. Crashes and usage errors often exit with 1 or 2.
REJECTED, FAILED = "REJECTED", "ERROR"


@dataclass(frozen=True)
class Outcome:
    """What an implementation did with one input: a report, a rejection or a failure."""

    report: Any = None
    rejected: bool = False
    error: str = ""


class Implementation(Protocol):
    kind: str
    value: str
    can_replay: bool

    def run(self, case_id: str, raw: bytes) -> Outcome: ...


class Reference:
    """The oracle in this package, called directly."""

    kind, value, can_replay = "reference", "settlement_evidence", True

    def run(self, case_id: str, raw: bytes) -> Outcome:
        try:
            return Outcome(report=evaluate(decode(raw)))
        except InputError:
            return Outcome(rejected=True)


class Command:
    """An external program. Exit code 0 means a report, 65 means the input was rejected."""

    kind, can_replay = "command", True

    def __init__(self, argv: Sequence[str], timeout: float = 10.0) -> None:
        self.argv = list(argv)
        self.timeout = timeout
        self.value = " ".join(self.argv)

    def run(self, case_id: str, raw: bytes) -> Outcome:
        try:
            done = subprocess.run(
                self.argv, input=raw, capture_output=True, timeout=self.timeout, check=False
            )
        except subprocess.TimeoutExpired:
            return Outcome(error=f"no answer within {self.timeout:g} s")
        except OSError as error:
            return Outcome(error=f"cannot start: {error.strerror or error}")
        if done.returncode == REJECTED_EXIT_CODE:
            return Outcome(rejected=True)
        if done.returncode != 0:
            message = done.stderr.decode("utf-8", "replace").strip().splitlines()
            return Outcome(error=f"exit code {done.returncode}: {message[-1] if message else ''}")
        return _parse(done.stdout)


class ResultsFolder:
    """Reports written by another system, one file per case, named after the case ID."""

    kind, can_replay = "results-folder", False

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.value = str(folder)

    def run(self, case_id: str, raw: bytes) -> Outcome:
        try:
            outcome = _parse((self.folder / f"{case_id}.json").read_bytes())
        except OSError:
            return Outcome(error="no result file")
        if outcome.report == {"rejected": True}:
            return Outcome(rejected=True)
        return outcome


def _parse(raw: bytes) -> Outcome:
    try:
        return Outcome(report=decode(raw))
    except InputError as error:
        return Outcome(error=f"output is not usable JSON: {error}")


@dataclass(frozen=True)
class CaseResult:
    case: Case
    expected: str
    actual: str
    verdict: bool
    core: bool | None = None  # None: does not apply to an input that must be rejected
    full: bool | None = None
    replay: bool | None = None  # None: one row only, or the implementation cannot be run again
    detail: str = ""

    @property
    def agrees(self) -> bool:
        return self.verdict and self.core is not False and self.replay is not False


@dataclass(frozen=True)
class Result:
    corpus: Corpus
    implementation: Implementation
    cases: list[CaseResult] = field(default_factory=list)

    @property
    def agrees(self) -> bool:
        """Verdicts, reasons, amounts, rejections and replays all match."""
        return bool(self.cases) and all(result.agrees for result in self.cases)

    @property
    def agrees_fully(self) -> bool:
        """As above, and every report is identical in every field."""
        return self.agrees and all(result.full is not False for result in self.cases)

    def summary(self) -> dict[str, int]:
        reports = [r for r in self.cases if not r.case.must_be_rejected]
        rejects = [r for r in self.cases if r.case.must_be_rejected]
        clean = [r for r in reports if r.expected == r.case.contract.clean]
        unclean = [r for r in reports if r.expected != r.case.contract.clean]
        closes = [r for r in unclean if r.case.contract is not ORDER]
        return {
            "reports": len(reports),
            "verdict": sum(r.verdict for r in reports),
            "core": sum(r.core is True for r in reports),
            "full": sum(r.full is True for r in reports),
            "replayable": sum(r.replay is not None for r in reports),
            "replay": sum(r.replay is True for r in reports),
            "rejects": len(rejects),
            "rejected": sum(r.verdict for r in rejects),
            "must_not_close": len(unclean),
            "false_clean": sum(r.actual == r.case.contract.clean for r in unclean),
            "must_close": len(clean),
            "false_alarm": sum(r.actual != r.expected for r in clean),
            "total_only_must_not_close": len(closes),
            "total_only_false_clean": sum(
                (r.case.expected or {})["total_only_check"] == "MATCH" for r in closes
            ),
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": RESULT_SCHEMA,
            "kit_version": __version__,
            "corpus": {"version": self.corpus.version, "cases_sha256": self.corpus.cases_sha256},
            "implementation": {
                "kind": self.implementation.kind,
                "value": self.implementation.value,
            },
            "environment": environment(),
            "summary": self.summary(),
            "agrees": {"core": self.agrees, "full": self.agrees_fully},
            "cases": [
                {
                    "id": r.case.id,
                    "contract": r.case.contract.schema,
                    "input": r.case.input,
                    "expected": r.expected,
                    "actual": r.actual,
                    "verdict": r.verdict,
                    "core": r.core,
                    "full": r.full,
                    "replay": r.replay,
                    "detail": r.detail,
                }
                for r in self.cases
            ],
        }


def environment() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}",
    }


def run(
    corpus: Corpus, implementation: Implementation, schemas: Sequence[str] | None = None
) -> Result:
    chosen = [c for c in corpus.cases if not schemas or c.contract.schema in schemas]
    return Result(corpus, implementation, [_run_case(case, implementation) for case in chosen])


def _run_case(case: Case, implementation: Implementation) -> CaseResult:
    outcome = implementation.run(case.id, case.raw)
    if case.must_be_rejected:
        actual = REJECTED if outcome.rejected else FAILED if outcome.error else "REPORT"
        return CaseResult(case, REJECTED, actual, outcome.rejected, detail=outcome.error)

    expected = verdict(case.contract, case.expected)
    if outcome.rejected or outcome.error:
        actual = REJECTED if outcome.rejected else FAILED
        return CaseResult(case, expected, actual, False, False, False, detail=outcome.error)
    try:
        actual = verdict(case.contract, outcome.report)
        same_core = core_fields(case.contract, outcome.report) == core_fields(
            case.contract, case.expected
        )
        if not isinstance(actual, str):
            raise TypeError("the verdict is not text")
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        detail = f"report lacks what the contract requires: {error}"
        return CaseResult(case, expected, FAILED, False, False, False, detail=detail)
    return CaseResult(
        case,
        expected,
        actual,
        verdict=actual == expected,
        core=same_core,
        full=same_report(outcome.report, case.expected),
        replay=_replay(case, implementation, outcome.report),
    )


def _replay(case: Case, implementation: Implementation, first: Any) -> bool | None:
    """Feed the same rows in reverse order. The report must not change."""
    if not implementation.can_replay:
        return None
    doc = reordered(case.contract, case.doc)
    if doc is None:
        return None
    again = implementation.run(case.id, canonical(doc))
    return same_report(again.report, first)


# --- output for people -------------------------------------------------------------------------


def as_text(result: Result) -> str:
    total = result.summary()
    lines = [
        f"corpus {result.corpus.version}  cases {result.corpus.cases_sha256[:12]}  synthetic only",
        f"implementation  {result.implementation.value}",
        "",
        f"{'contract':<26}{'verdict':>9}{'core':>9}{'full':>9}{'replay':>9}{'rejects':>9}",
    ]
    for schema in dict.fromkeys(r.case.contract.schema for r in result.cases):
        part = Result(
            result.corpus,
            result.implementation,
            [r for r in result.cases if r.case.contract.schema == schema],
        ).summary()
        lines.append(f"{schema:<26}" + _counts(part))
    lines.append(f"{'all':<26}" + _counts(total))
    lines += [
        "",
        f"closed although it must not close: {total['false_clean']} of {total['must_not_close']}",
        f"held back although it must close:  {total['false_alarm']} of {total['must_close']}",
    ]
    if total["total_only_must_not_close"]:
        lines.append(
            "for comparison, a total-only check closes "
            f"{total['total_only_false_clean']} of {total['total_only_must_not_close']} "
            "payout-close cases that must not close"
        )
    failures = [r for r in result.cases if not r.agrees or r.full is False]
    if failures:
        lines += ["", "differences:"]
        lines += [f"  {r.case.id}: {_difference(r)}" for r in failures]
    lines += ["", _conclusion(result)]
    return "\n".join(lines)


def as_markdown(result: Result) -> str:
    env = environment()
    lines = [
        "| Item | Value |",
        "| --- | --- |",
        f"| Implementation | `{result.implementation.value}` |",
        f"| Kit | {__version__} |",
        f"| Corpus | {result.corpus.version}, cases `{result.corpus.cases_sha256}` |",
        f"| Environment | Python {env['python']}, {env['platform']} |",
        f"| Result | {_conclusion(result)} |",
        "",
        "| Input | Expected | Actual | Core | Full | Replay |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in result.cases:
        marks = " | ".join(_mark(value) for value in (r.core, r.full, r.replay))
        lines.append(f"| `{r.case.input}` | {r.expected} | {r.actual} | {marks} |")
    return "\n".join(lines)


def as_json(result: Result) -> str:
    return json.dumps(result.as_dict(), indent=2, ensure_ascii=False)


def _counts(part: dict[str, int]) -> str:
    pairs = (
        ("verdict", "reports"),
        ("core", "reports"),
        ("full", "reports"),
        ("replay", "replayable"),
        ("rejected", "rejects"),
    )
    return "".join(f"{f'{part[got]}/{part[of]}' if part[of] else '-':>9}" for got, of in pairs)


def _difference(result: CaseResult) -> str:
    if result.detail:
        return result.detail
    if not result.verdict:
        return f"expected {result.expected}, got {result.actual}"
    if result.core is False:
        return "same verdict, different reasons or amounts"
    if result.replay is False:
        return "the report changes when the rows are reordered"
    return "same core, other fields of the report differ"


def _mark(value: bool | None) -> str:
    return "n/a" if value is None else "yes" if value else "NO"


def _conclusion(result: Result) -> str:
    if result.agrees_fully:
        return "AGREES with every expected report of this synthetic corpus"
    if result.agrees:
        return "AGREES on verdicts, reasons and amounts; some reports differ in other fields"
    return "DOES NOT AGREE with this synthetic corpus"
