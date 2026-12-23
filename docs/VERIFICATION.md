# Verification record

What was run for release 0.4.0, where, and with which result. `make check` repeats most of it on your
machine.

## Environments

| | |
| --- | --- |
| Machine | Linux x86_64, 2 processor cores |
| Python | 3.13.18 for everything. 3.10.22, 3.11.18, 3.12.16 and 3.14.11 for the tests |
| Node.js | 22.24.0 for everything. 22.14.0 and 24.24.0 for a short check |
| Docker | 29.10.2 with `python:3.13-slim` |
| Corpus | 0.4.0, `cases_sha256` `9b4c06a27365584c99aef829c071c46222e4cf2388a2743daf35979be5d05199` |

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tests | `python -m unittest discover -s tests` | 108 passed, 0 failed, 0 skipped. The 35 tests of 0.3 are among them |
| Tests with the standard library only | the same in the `slim` images of Python 3.10, 3.11, 3.12 and 3.14 | 102 passed, 0 failed, 6 skipped in each. The skipped ones need Node.js or jsonschema |
| Style and types | `ruff check .`, `ruff format --check .`, `mypy` | no findings |
| Node.js implementation on the corpus | `python -m settlement_evidence conformance --require full -- node implementations/node/evaluate.mjs` | 65 of 65 |
| Both implementations on random inputs | `python tools/cross_check.py --count 60000 --seed 1`, then seeds 2 and 3 | 180,000 inputs, no difference |
| Planted mistakes | `python tools/mutation_check.py` | 36 of 36 noticed |
| Package | wheel installed into an empty environment, then `settlement-evidence conformance` | 65 of 65 |
| Container | `docker build`, then run read-only, without network or privileges, with 128 MB | healthy, about 20 MB of memory when idle, stopped in under a second with exit code 0 |

The order-level and payout-close v1 oracles were rewritten for readability. A separate comparison with
the code of 0.3 on 140,000 random inputs found no difference. That script is not part of the repository.

## Still open

- No implementation from outside this repository has been tested.
- The answers follow from the written rules. A review by settlement practitioners outside the project is
  still to be done.
- No hosted deployment was made. The Railway settings in [DEPLOY.md](DEPLOY.md) follow its documentation.
- Windows and macOS were not tested.
- No real settlement record, chain or bank interface was used, and none is planned for this kit.

## Results per case

`python -m settlement_evidence conformance --require full --format markdown -- node implementations/node/evaluate.mjs`

Paths are relative to `corpus/`. *Core* and *full* do not apply to inputs that must be rejected.

| Input | Expected | Actual | Core | Full | Replay |
| --- | --- | --- | --- | --- | --- |
| `inputs/order-v1/partial-refund-gap.json` | DIFFERENCE | DIFFERENCE | yes | yes | yes |
| `inputs/order-v1/duplicate-refund-delayed-payout.json` | ARITHMETIC_MATCH | ARITHMETIC_MATCH | yes | yes | yes |
| `inputs/order-v1/missing-identity.json` | REVIEW | REVIEW | yes | yes | yes |
| `inputs/order-v1/anchor-is-not-deposit.json` | REVIEW | REVIEW | yes | yes | yes |
| `inputs/order-v1/usdc-exact-units.json` | ARITHMETIC_MATCH | ARITHMETIC_MATCH | yes | yes | yes |
| `inputs/order-v1/fx-not-implicit.json` | REVIEW | REVIEW | yes | yes | yes |
| `inputs/payout-close-v1/correct.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v1/swapped.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v1/missing.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/one-receipt-all-agree.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/refund-in-next-batch.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/split-across-receipts.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/exact-duplicate-rows.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/fees-netted.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/nothing-to-pay-merchant.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/other-batch-noise.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/second-observer-still-pending.json` | FIXTURE_MATCH | FIXTURE_MATCH | yes | yes | yes |
| `inputs/payout-close-v2/refund-charged-to-wrong-merchant.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/refund-not-deducted.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/refund-left-in-closed-batch.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/one-unit-swap-large-amounts.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/conflicting-payout-id.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/payout-claimed-in-two-batches.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/conflicting-refund-id.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/conflicting-receipt.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/payout-in-other-asset.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/payout-in-other-scale.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/sale-in-other-asset.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/receipt-in-other-asset.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/receipt-on-other-network.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/receipt-observation-conflict.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/observers-disagree.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/observed-on-other-network.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/payout-cites-unknown-receipt.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/payout-to-unknown-merchant.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/receipt-over-allocated.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/refund-exceeds-sales.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/second-split-missing.json` | BLOCK | BLOCK | yes | yes | yes |
| `inputs/payout-close-v2/no-payout-rows.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/one-merchant-missing.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/payout-without-id.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/sale-without-id.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/receipt-not-observed.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/receipt-self-attested.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/receipt-pending.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/receipt-remainder.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/payout-close-v2/wrong-batch-selected.json` | INCONCLUSIVE | INCONCLUSIVE | yes | yes | yes |
| `inputs/rejected/order-v1/repeated-order-id.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/order-v1/payout-from-the-ledger.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/order-v1/receipt-with-an-amount.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v1/repeated-merchant-row.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v1/not-marked-synthetic.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/amount-with-decimal-point.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/amount-as-json-number.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/amount-with-leading-zero.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/amount-negative.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/amount-too-long.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/scale-out-of-range.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/asset-in-lower-case.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/real-network-name.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/not-marked-synthetic.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/unknown-ledger-kind.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/unknown-field.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/missing-field.json` | REJECTED | REJECTED | n/a | n/a | n/a |
| `inputs/rejected/payout-close-v2/no-receipt.json` | REJECTED | REJECTED | n/a | n/a | n/a |
