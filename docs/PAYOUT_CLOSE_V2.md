# Payout-close contract v2

One question, asked for one payout batch: **do the records show that every merchant received
exactly what this batch owes them?**

An implementation reads one JSON document and writes one JSON report. Given the same input, two
implementations must write the same report. The words MUST and MAY are used in the sense of
RFC 2119.

- Input schema: [`payout-close-fixture.v2.schema.json`](../corpus/schemas/payout-close-fixture.v2.schema.json)
- Report schema: [`payout-close-report.v2.schema.json`](../corpus/schemas/payout-close-report.v2.schema.json)
- Reason codes: [REASON_CODES.md](REASON_CODES.md)

## What v2 adds to v1

[Version 1](PAYOUT_CLOSE_V1.md) covers one receipt and one allocation row per merchant. Version 2
adds the situations in which a total still balances while a merchant is paid wrongly, or in which
the evidence is too thin to say:

- a refund approved after its sale was paid out, deducted in a later batch
- one merchant paid through several payouts and several receipts
- rows that are repeated, contradict each other or carry no identity
- rows in another asset or scale, and receipts on another network
- receipts that nobody except the operator has seen

Version 1 stays valid and frozen.

## Input

The document has exactly these keys: `schema`, `synthetic`, `case_id`, `close`, `receipts`,
`observations`, `ledger`, `payouts`. Every object below has exactly the listed keys.

| Object | Keys | Meaning |
| --- | --- | --- |
| `close` | `batch_ref`, `operator_ref`, `network_ref`, `asset`, `scale` | The batch under test, who operates the payout, and the one network and unit it settles in |
| `receipts[]` | `receipt_ref`, `network_ref`, `asset`, `scale`, `amount_minor` | Settlement receipts that the operator says funded this batch. 1 to 100 rows |
| `observations[]` | `observer_ref`, `receipt_ref`, `network_ref`, `asset`, `scale`, `amount_minor`, `state` | What an observer saw of a receipt. `state` is `confirmed` or `pending`. 0 to 500 rows |
| `ledger[]` | `source_id`, `merchant_ref`, `batch_ref`, `kind`, `asset`, `scale`, `amount_minor` | What merchants are owed. `kind` is `charge`, `refund` or `fee`. 1 to 10,000 rows |
| `payouts[]` | `source_id`, `merchant_ref`, `batch_ref`, `receipt_ref`, `asset`, `scale`, `amount_minor` | What the payout statement says was paid, and from which receipt. 0 to 10,000 rows |

Field rules:

- `schema` is `payout-close-fixture/v2` and `synthetic` is `true`.
- References and IDs match `[A-Za-z0-9_.:/-]{1,128}`. Only `source_id` MAY be `null`, which means the
  export gave the row no identity.
- `amount_minor` is a string: `0`, or 1 to 38 digits without a leading zero. It counts the smallest
  unit, so 90 USDC at scale 6 is `"90000000"`.
- `scale` is an integer from 0 to 18. `asset` matches `[A-Z0-9]{2,12}`.
- `network_ref` ends in `-fixture`. Real chain identifiers are refused, which keeps live data out of
  the kit.

An input that breaks a rule MUST be rejected without a report. Amounts MUST be added exactly.
Floating-point arithmetic fails the corpus.

## Evaluation

The *unit* of a row is its `asset` and `scale` together. A row is *in the batch* when its
`batch_ref` equals `close.batch_ref`. Rows that belong to other batches matter only in step 1.

### 1. Resolve identities

Group `ledger` rows by `source_id`, `payouts` rows by `source_id`, and `receipts` rows by
`receipt_ref`. Each list is grouped separately. Group across all batches, then look only at groups
with at least one row in the batch. Every receipt counts as in the batch.

- All rows of a group are identical: keep one. If there was more than one, report
  `EXACT_DUPLICATE_IGNORED` and add the number of extra rows to `exact_duplicates_ignored`.
- Rows of a group differ in any field: report `CONFLICTING_RECORD` and drop the group.
- An in-batch row has `source_id: null`: report `MISSING_SOURCE_ID` and drop the row.

### 2. Check units

A kept ledger or payout row whose unit differs from the unit of `close` is reported as
`ASSET_OR_SCALE_MISMATCH` and dropped. No conversion is ever inferred.

**A dropped row makes unknown every total it would have fed.** An unknown total is written as `null`
and is not compared with anything. This way one bad row gives one reason instead of a chain of
misleading ones.

### 3. Compare each merchant

The merchants of the batch are those named by at least one in-batch ledger row, dropped rows
included. If there is no such row, report `EMPTY_BATCH`.

- `expected_minor` is charges minus refunds minus fees over the kept ledger rows. It is `null` if a
  ledger row of the merchant was dropped.
- `allocated_minor` is the sum of the kept payout rows, `"0"` when there are none. It is `null` if a
  payout row of the merchant was dropped.
- `difference_minor` is expected minus allocated, or `null` if either is `null`. A positive number
  means the merchant is short.

Then, for each merchant, report at most one of these, in this order:

1. Expected is known and below zero: `NEGATIVE_EXPECTED_AMOUNT`. Carrying a debt into a later batch
   is outside this version.
2. Both are known and differ, and the merchant has no payout row: `MISSING_MERCHANT_ALLOCATION`.
3. Both are known and differ: `MERCHANT_ALLOCATION_MISMATCH`.

A merchant who is owed exactly zero and has no payout row is settled.

A kept payout row that names a merchant outside the batch is reported as `UNKNOWN_MERCHANT`. One that
cites a receipt absent from `receipts` is reported as `UNKNOWN_RECEIPT`. Both rows still count toward
the totals they name.

### 4. Check each receipt

This step covers every receipt that was not dropped in step 1.

- Its unit differs from the unit of `close`: `ASSET_OR_SCALE_MISMATCH`. Its `amount_minor` is
  written as `null`.
- Its `network_ref` differs from `close.network_ref`: `NETWORK_REF_MISMATCH`.
- `allocated_minor` is the sum of the kept payout rows that cite it. It is `null` if an in-batch
  payout row that cites it was dropped.
- `unallocated_minor` is amount minus allocated, or `null` if either is `null`. Below zero:
  `RECEIPT_OVER_ALLOCATED`. Above zero: `RECEIPT_NOT_FULLY_ALLOCATED`.

A receipt is assumed to fund one batch only.

Next, take the observations of that receipt whose `observer_ref` differs from `close.operator_ref`.
An operator cannot confirm its own receipt.

| Situation | `observation` | Reason |
| --- | --- | --- |
| None are left | `MISSING` | `MISSING_INDEPENDENT_OBSERVATION` |
| Any of them differs from the receipt in network, asset, scale or amount | `CONFLICT` | `RECEIPT_OBSERVATION_CONFLICT` |
| None conflicts and at least one is `confirmed` | `CONFIRMED` | |
| None conflicts and all are `pending` | `PENDING` | `RECEIPT_NOT_CONFIRMED` |

Observations of receipts that are not listed are ignored.

### 5. Run the total-only check

This is the check the corpus exists to improve on. It sees amounts and units and nothing else.

- `receipt_total_minor` is the sum of all receipts, or `null` if a receipt was dropped or has another
  unit. The network plays no part.
- `expected_total_minor` is the sum over all merchants, or `null` if any of them is `null`.
- `total_only_check` is `NOT_COMPARABLE` if either total is `null`, `MATCH` if they are equal, and
  `MISMATCH` otherwise.

It works on the rows as cleaned in steps 1 and 2, so it is at least as good as a plain comparison of
exports.

### 6. Decide

Every reason has an effect: `block`, `inconclusive` or `info`.

- Any `block` reason: `BLOCK`. The records contradict each other.
- Otherwise any `inconclusive` reason: `INCONCLUSIVE`. The records are not enough to tell.
- Otherwise: `FIXTURE_MATCH`. The synthetic records agree.

`FIXTURE_MATCH` says nothing about real money. The report always carries
`"receipt_authentication": "NOT_PERFORMED"` and `"production_authorization": false`.

## Report

| Key | Content |
| --- | --- |
| `schema`, `case_id`, `batch_ref`, `asset`, `scale` | `payout-close-report/v2` and values copied from the input |
| `merchant_aware_check` | The verdict of step 6 |
| `total_only_check` | The result of step 5 |
| `reason_codes` | Every code that occurs in `findings`, once each |
| `findings[]` | `code`, `subject` and `ref`: which record to look at |
| `merchants[]` | `merchant_ref`, `expected_minor`, `allocated_minor`, `difference_minor` |
| `receipts[]` | `receipt_ref`, `amount_minor`, `allocated_minor`, `unallocated_minor`, `observation` |
| `receipt_total_minor`, `expected_total_minor` | The two totals of step 5 |
| `exact_duplicates_ignored` | Extra identical rows skipped in step 1 |
| `receipt_authentication`, `production_authorization` | Always `NOT_PERFORMED` and `false` |

`subject` is `receipt`, `ledger`, `payout` or `merchant`. `ref` depends on it:

| Subject | `ref` |
| --- | --- |
| `receipt` | `receipt_ref` |
| `merchant` | `merchant_ref` |
| `ledger`, `payout` | `source_id` |
| `ledger`, `payout` with `MISSING_SOURCE_ID` | `merchant_ref`, because the row has no ID |
| `ledger` with `EMPTY_BATCH` | `batch_ref` |

Amounts in the report are integer strings and may start with `-`. Lists are sorted in ASCII order:
`reason_codes` by code, `merchants` by `merchant_ref`, `receipts` by `receipt_ref`, and `findings` by
`code`, then `subject`, then `ref`. Two identical findings are written once. The order of rows in the
input therefore never changes the report.
