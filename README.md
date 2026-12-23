# Stablecoin Settlement Conformance

**The total matches. Does every payout?** [한국어](README.ko.md)

One settlement transfer often pays many merchants. When its amount equals the ledger total, the batch
looks closed. It looks the same when a refund was deducted from the wrong merchant, when a payout was
counted for two batches, or when nobody except the operator has seen the transfer.

This repository tests software that decides whether such a batch may be closed. It has written rules,
synthetic cases with known answers, two implementations of the rules, and a runner that checks yours.

Here is one receipt of 190 USDC and three ways it can be paid out:

| | Owed | Correct | Swapped | No record |
| --- | ---: | ---: | ---: | ---: |
| Merchant A | 90 | 90 | **100** | unknown |
| Merchant B | 100 | 100 | **90** | unknown |
| Receipt | 190 | 190 | 190 | 190 |
| Totals only | | equal | equal | equal |
| Each merchant | | `FIXTURE_MATCH` | `BLOCK` | `INCONCLUSIVE` |

## Try it

Python 3.10 or later. There is nothing to install.

```sh
git clone https://github.com/minikwave/stablecoin-settlement-conformance
cd stablecoin-settlement-conformance

python -m settlement_evidence evaluate corpus/inputs/payout-close-v1/swapped.json
python -m settlement_evidence.demo    # all cases at http://127.0.0.1:8080, in English and Korean
```

## Test your implementation

Write a program in any language that reads one input on stdin and prints its report. Then run:

```sh
python -m settlement_evidence conformance -- your-program --its-options
```

```text
contract                    verdict     core     full   replay  rejects
settlement-evidence/v1          6/6      6/6      6/6      6/6      3/3
payout-close-fixture/v1         3/3      3/3      3/3      3/3      2/2
payout-close-fixture/v2       38/38    38/38    38/38    38/38    13/13
all                           47/47    47/47    47/47    47/47    18/18

closed although it must not close: 0 of 36
held back although it must close:  0 of 11
```

If your check runs as a SQL job or inside a product, write one report file per case and pass the folder
with `--results`. [docs/CONFORMANCE.md](docs/CONFORMANCE.md) describes both ways and what the columns
mean.

The rules are in three short documents:

- [Payout close v2](docs/PAYOUT_CLOSE_V2.md): several receipts, split payouts, refunds in later batches,
  independent observation. Start here.
- [Payout close v1](docs/PAYOUT_CLOSE_V1.md): the three cases above.
- [Single orders](docs/ORDER_EVIDENCE_V1.md): sale minus refunds and fees against the payout.

## What the corpus covers

47 inputs with an expected report and 18 that must be rejected. [docs/CASES.md](docs/CASES.md) tells the
story of each one.

- Refunds deducted from the wrong merchant, in the wrong batch or not at all
- Payouts split across receipts, partly missing, or claimed by two batches
- Rows that are repeated, contradict each other or carry no ID
- Another asset, another decimal scale, another network
- Receipts that are unobserved, unconfirmed, disputed or confirmed only by their own operator
- Amounts whose difference disappears in floating-point arithmetic
- A batch with no rows, which must not pass as clean

A total-only check passes 21 of the 32 payout-close cases that must not be closed. The cases were
chosen to show how this happens, so the number describes the corpus and not how often it happens in
practice.

## How the answers are checked

- **Separately from the oracle.** Every case has an answer that was decided from the rules and written
  down on its own. The tests compare it with what the oracle says.
- **Twice.** The [Node.js implementation](implementations/node) follows the documents instead of the
  Python code. Both agree on every case and on 180,000 random inputs. The same team wrote both, so an
  implementation from outside would be a stronger test and is very welcome.
- **Against mistakes.** 36 typical errors, such as counting a repeated row or trusting an operator's own
  confirmation, are planted in the oracle one at a time. Each one makes at least one case fail.

[docs/VERIFICATION.md](docs/VERIFICATION.md) has the commands, environments and results of the release.

## What a match means

`FIXTURE_MATCH` means that synthetic records agree with each other. It is never a permission to pay.
Nothing here authenticates a receipt, reads a chain, checks finality or moves money, and inputs that
name a real network are refused. [docs/BOUNDARIES.md](docs/BOUNDARIES.md) lists what a production system
has to add.

Passing the corpus shows agreement with these cases. It is not a certification.

## Where it fits

The vocabulary follows the public description of [PayChain](https://paychain-labs.payprotocol.io/):
results are recorded as receipts, receipts are batched, and batches are anchored on chain. The contracts
here ask the next question. A receipt or an anchor shows that something was recorded. The payout
statement shows who was paid. This is an independent test suite, not an official PayChain
implementation, and it does not connect to PayChain.

| Project | Its question | How this one differs |
| --- | --- | --- |
| [softledger-mcp](https://github.com/minikwave/softledger-mcp) | Which later payout carries this refund, and what is the audit trail? | That is an engine with its own dataset. This is a set of cases for testing any engine |
| [verification-core](https://github.com/minikwave/verification-core) | May an agent continue after it received a payment result? | That decides one action. This closes a batch of many merchants |
| [nxtn-receipts](https://github.com/minikwave/nxtn-receipts) | Do the transfers on chain match the payout file of one order? | That reads public chain data. This never does |

## Contributing

New cases and implementations in other languages are the most useful contributions. See
[CONTRIBUTING.md](CONTRIBUTING.md). Please never attach real settlement records.

## License

[Apache License 2.0](LICENSE). Copyright 2026 Blockwave Labs Co., Ltd. See [NOTICE](NOTICE).
