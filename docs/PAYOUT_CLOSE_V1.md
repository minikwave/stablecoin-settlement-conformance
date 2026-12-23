# Payout-close contract v1

One omnibus receipt pays several merchants. **Does each merchant get what the ledger says, or does
only the total agree?**

This contract is frozen. It holds the three cases the kit started with. Newer situations are covered
by [version 2](PAYOUT_CLOSE_V2.md).

- Input schema: [`payout-close-fixture.v1.schema.json`](../corpus/schemas/payout-close-fixture.v1.schema.json)
- Report schema: [`payout-close-report.v1.schema.json`](../corpus/schemas/payout-close-report.v1.schema.json)
- Reason codes: [REASON_CODES.md](REASON_CODES.md)

## The three cases

The receipt is the same object in all three: 190 USDC. Merchant A sold 100 and refunded 10, merchant B
sold 100.

| Case | Merchant A | Merchant B | Total only | Per merchant |
| --- | ---: | ---: | --- | --- |
| [`correct`](../corpus/inputs/payout-close-v1/correct.json) | 90 | 100 | `MATCH` | `FIXTURE_MATCH` |
| [`swapped`](../corpus/inputs/payout-close-v1/swapped.json) | 100 | 90 | `MATCH` | `BLOCK` |
| [`missing`](../corpus/inputs/payout-close-v1/missing.json) | unknown | unknown | `MATCH` | `INCONCLUSIVE` |

The receipt, its asset and its network name are illustrations. No such token or transaction exists.

## Input

The document has the keys `schema` (`payout-close-fixture/v1`), `synthetic` (`true`), `case_id`,
`receipt`, `merchant_ledger` and `allocation`, and no others.

| Object | Keys | Rows |
| --- | --- | --- |
| `receipt` | `fixture_ref`, `network_hint`, `asset`, `scale`, `amount_minor` | one |
| `merchant_ledger[]` | `merchant_ref`, `gross_minor`, `prior_refund_minor` | 1 to 1,000, one per merchant |
| `allocation[]` | `merchant_ref`, `receipt_ref`, `amount_minor` | up to 1,000, one per merchant, or `null` for the whole list when no evidence exists |

`network_hint` is always `paychain-testnet-fixture`. IDs, amounts, assets and scales follow the same
rules as in [version 2](PAYOUT_CLOSE_V2.md#input). All amounts use the unit of the receipt. An input
that breaks a rule, or lists a merchant twice, MUST be rejected without a report.

## Evaluation

Expected is gross minus prior refund for each merchant.

| Condition | Reason | Effect |
| --- | --- | --- |
| Expected of a merchant is below zero | `NEGATIVE_EXPECTED_AMOUNT` | block |
| The sum of all expected amounts differs from the receipt | `OMNIBUS_TOTAL_MISMATCH` | block |
| An allocation row cites another receipt | `ALLOCATION_RECEIPT_MISMATCH` | block |
| An allocation row names a merchant without a ledger row | `UNKNOWN_MERCHANT` | block |
| `allocation` is a list and its sum differs from the receipt | `ALLOCATION_TOTAL_MISMATCH` | block |
| A merchant's allocated amount differs from expected | `MERCHANT_ALLOCATION_MISMATCH` | block |
| A merchant has no allocation row | `MISSING_MERCHANT_ALLOCATION` | inconclusive |

Any `block` reason gives `BLOCK`. Otherwise any `inconclusive` reason gives `INCONCLUSIVE`. Otherwise
the verdict is `FIXTURE_MATCH`.

`total_only_check` is `MATCH` when the sum of all expected amounts equals the receipt, otherwise
`MISMATCH`. It never looks at the allocation, which is the point of the comparison.

## Report

`schema` (`payout-close-report/v1`), `case_id`, `asset`, `scale`, `receipt_fixture_ref`,
`receipt_amount_display` (the receipt amount with a decimal point), `total_only_check`,
`merchant_aware_check`, `reason_codes` in ASCII order, `merchants` in the order of `merchant_ref`,
`receipt_authentication` (always `NOT_PERFORMED`) and `production_authorization` (always `false`).

Each entry of `merchants` has `merchant_ref`, `expected_minor` and `allocated_minor`. The last one is
`null` when the merchant has no allocation row.
