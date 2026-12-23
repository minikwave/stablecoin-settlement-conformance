"""Command line: evaluate an input, reproduce a report, or test an implementation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__, conformance, corpus
from .contracts import CONTRACTS, evaluate
from .core import MAX_INPUT_BYTES, InputError, decode, same_report

EXIT_OK, EXIT_DIFFERENT, EXIT_CANNOT_RUN = 0, 1, 2
EXIT_REJECTED = conformance.REJECTED_EXIT_CODE


def _read(name: str) -> Any:
    if name == "-":
        return decode(sys.stdin.buffer.read(MAX_INPUT_BYTES + 1))
    with Path(name).open("rb") as file:
        return decode(file.read(MAX_INPUT_BYTES + 1))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="settlement-evidence",
        description="Offline checks over synthetic settlement records. Never authorizes a payment.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    # compare and compare-close are the v0.3 names of evaluate.
    run = commands.add_parser(
        "evaluate",
        aliases=["compare", "compare-close"],
        help="write the reference report for one input",
    )
    run.add_argument("input", help="a JSON file, or - for stdin")

    verify = commands.add_parser("verify", help="recompute a report and compare it")
    verify.add_argument("input")
    verify.add_argument("report")

    test = commands.add_parser(
        "conformance",
        help="test an implementation against the corpus",
        description="Test an implementation against the corpus. "
        "Put its command after --. Without one, the reference oracle tests itself.",
        usage="%(prog)s [options] [-- COMMAND ...]",
    )
    test.add_argument("--contract", action="append", choices=sorted(CONTRACTS), help="repeatable")
    test.add_argument("--results", type=Path, help="folder with one report file per case")
    test.add_argument(
        "--require",
        choices=("core", "full"),
        default="core",
        help="what counts as success: verdicts, reasons and amounts (core), or every field (full)",
    )
    test.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    test.add_argument("--timeout", type=float, default=10.0, help="seconds per case")
    test.add_argument("--corpus", type=Path, help="folder that holds manifest.json")
    return parser


def _conformance(options: argparse.Namespace, command: list[str]) -> int:
    implementation: conformance.Implementation
    if options.results:
        implementation = conformance.ResultsFolder(options.results)
    elif command:
        implementation = conformance.Command(command, options.timeout)
    else:
        implementation = conformance.Reference()
    result = conformance.run(corpus.load(options.corpus), implementation, options.contract)
    writers = {
        "text": conformance.as_text,
        "json": conformance.as_json,
        "markdown": conformance.as_markdown,
    }
    print(writers[options.format](result))
    success = result.agrees_fully if options.require == "full" else result.agrees
    return EXIT_OK if success else EXIT_DIFFERENT


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    command: list[str] = []
    if "--" in arguments:
        split = arguments.index("--")
        arguments, command = arguments[:split], arguments[split + 1 :]
    parser = _parser()
    options = parser.parse_args(arguments)
    if command and (options.command != "conformance" or options.results):
        parser.error("a command after -- only goes with conformance, and not with --results")
    try:
        if options.command == "conformance":
            return _conformance(options, command)
        doc = _read(options.input)
        if options.command == "verify":
            if same_report(evaluate(doc), _read(options.report)):
                print("REPRODUCED_REPORT (arithmetic only)")
                return EXIT_OK
            print("REPORT_MISMATCH", file=sys.stderr)
            return EXIT_DIFFERENT
        print(json.dumps(evaluate(doc), sort_keys=True, indent=2))
        return EXIT_OK
    except InputError as error:
        print(f"INPUT_REJECTED: {error}", file=sys.stderr)
        return EXIT_REJECTED
    except (corpus.CorpusError, OSError) as error:
        print(f"CANNOT_RUN: {error}", file=sys.stderr)
        return EXIT_CANNOT_RUN


if __name__ == "__main__":
    raise SystemExit(main())
