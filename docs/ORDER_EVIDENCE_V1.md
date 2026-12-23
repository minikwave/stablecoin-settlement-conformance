# Order-level evidence contract v1

One question per order: **is the payout equal to the sale minus refunds minus fees?**

This is the supporting contract of the kit. The payout-close contracts ask the harder question of
whether the right merchant was paid.

- Input schema: [`settlement-evidence.v1.schema.json`](../corpus/schemas/settlement-evidence.v1.schema.json)
- Report schema: [`settlement-evidence-report.v1.schema.json`](../corpus/schemas/settlement-evidence-report.v1.schema.json)
- Reason codes: [REASON_CODES.md](REASON_CODES.md)

## Input

The document has the keys `schema` (`settlement-evidence/v1`), `synthetic` (a boolean), `orders` and
`records`, and no others.

- `orders[]` has `id`, `asset`, `scale`. 1 to 1,000 rows. An `id` may occur once.
- `records[]` has `source`, `id`, `order_ref`, `kind`, `asset`, `scale`, `amount_minor`. 0 to 10,000
  rows.

A record's `kind` fixes its `source`, so a payout can never vouch for itself:

| `kind` | `source` | Amount fields |
| --- | --- | --- |
| `charge`, `refund`, `fee` | `order_ledger` | required |
| `payout` | `payout_statement` | required |
| `receipt`, `anchor` | `paychain_fixture` | all `null` |

IDs, amounts, assets and scales follow the same rules as in
[payout close v2](PAYOUT_CLOSE_V2.md#input). A record's `id` and `order_ref` may be `null`.

`receipt` and `anchor` records only say that something was recorded. Nothing checks them against a
chain.

## Evaluation

### 1. Place the records

*Unresolved* entries have `source`, `id` and `reason`.

1. For every record whose `order_ref` is not one of the orders, add the unresolved entry
   `UNMATCHED_ORDER_REF`.
2. For every record without an `id`, add the unresolved entry `MISSING_SOURCE_ID` with `id: null`,
   give the same reason to its order if there is one, and set the record aside.
3. Group the rest by `source` and `id`.
   - The records of a group differ: add one unresolved entry `CONFLICTING_RECORD`, give that reason to
     every order the group names, and set the group aside.
   - They are identical: keep one and add the extra ones to `exact_duplicates_ignored`. If there were
     extra ones, give the order the reason `EXACT_DUPLICATE_IGNORED`.

### 2. Add up each order

Only kept records that name the order count.

- A record with another asset or scale: `ASSET_OR_SCALE_MISMATCH`. It is left out of the sums and
  counts.
- `expected_minor` is charges minus refunds minus fees. `observed_minor` is the sum of payouts.
  `difference_minor` is expected minus observed.
- No charge: `MISSING_CHARGE`. More than one: `MULTIPLE_CHARGES`.
- Expected below zero: `ADJUSTMENTS_EXCEED_CHARGE`.
- No payout: `MISSING_PAYOUT_STATEMENT`.
- No receipt record: `NO_FIXTURE_RECEIPT`. If there is an anchor record nevertheless, also
  `ANCHOR_WITHOUT_RECEIPT`.
- Any unresolved entry anywhere in the document: `UNRESOLVED_INPUT_RECORDS` for every order, because
  the missing record could belong to any of them.

### 3. Decide

- Any reason other than `NO_FIXTURE_RECEIPT` and `EXACT_DUPLICATE_IGNORED`: `REVIEW`.
- Otherwise a difference other than zero: `DIFFERENCE`, with the added reason `PAYOUT_DIFFERENCE`.
- Otherwise: `ARITHMETIC_MATCH`. The numbers agree. It says nothing about who supplied them.

## Report

The [report schema](../corpus/schemas/settlement-evidence-report.v1.schema.json) lists every key. The
values that are not obvious:

- `orders` is sorted by `order_id`, `reasons` in ASCII order, and both `source_refs` and
  `unresolved_records` by their deterministic encoding (below).
- `source_refs` names each kept record of the order by `source`, `id` and `kind`.
- `components_minor` holds the four sums. The `_display` values repeat the amounts with a decimal
  point for people to read.
- `fixture_receipt_status` and `fixture_anchor_status` are `PRESENT_UNVERIFIED` or `ABSENT`.
  `payout_status` is `STATEMENT_PRESENT_UNVERIFIED` when a payout was counted, otherwise
  `NO_STATEMENT`. `finality` is always `NOT_ESTABLISHED`, and `payment_authorization` is always
  `false`.

### Digests

Both digests are the SHA-256, in lower-case hex, of a deterministic encoding: JSON with keys sorted in
ASCII order, no spaces, and non-ASCII characters written as `\u` escapes. It covers the restricted
values of this contract and is not a full RFC 8785 implementation.

- `input_sha256` covers `schema`, `synthetic`, `orders` sorted by `id`, and `records` sorted by their
  own encoding. The order of rows in the input therefore plays no part.
- `report_sha256` covers the report without this key.

A digest shows that a report was not altered after it was computed. It does not show who computed it.
