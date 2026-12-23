"""Compare the Python oracle with the Node implementation on many random inputs.

    python tools/cross_check.py --count 50000 --seed 1

Exit code 1 if they differ anywhere. The first difference is printed in full.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from random_inputs import inputs
from settlement_evidence.contracts import contract_of, evaluate, verdict
from settlement_evidence.core import InputError, canonical, decode

NODE = ["node", str(ROOT / "implementations" / "node" / "evaluate-lines.mjs")]


def reference(raw: bytes) -> tuple[object, str]:
    try:
        doc = decode(raw)
        report = evaluate(doc)
    except InputError:
        return {"rejected": True}, "REJECTED"
    return report, f"{contract_of(doc).schema} {verdict(contract_of(doc), report)}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--count", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=1)
    options = parser.parse_args()

    raws = inputs(options.seed, options.count)
    lines = b"".join(base64.b64encode(raw) + b"\n" for raw in raws)
    node = subprocess.run(NODE, input=lines, capture_output=True, check=False)
    answers = node.stdout.splitlines()
    if node.returncode or len(answers) != len(raws):
        print(node.stderr.decode("utf-8", "replace") or "the Node process gave too few answers")
        return 1

    seen: Counter[str] = Counter()
    for raw, answer in zip(raws, answers, strict=True):
        expected, kind = reference(raw)
        actual = json.loads(answer)
        if canonical(expected) != canonical(actual):
            print("DIFFERENT for this input:", raw.decode("utf-8", "replace"), sep="\n")
            print("python:", json.dumps(expected), "node:  ", json.dumps(actual), sep="\n")
            return 1
        seen[kind] += 1

    for kind, number in sorted(seen.items()):
        print(f"{number:>8}  {kind}")
    print(f"{len(raws):>8}  inputs from seed {options.seed}, no difference")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
