# From real records to the contract

The kit ships no connector. This page helps those who write one inside their own system, and those who
review it. The names are the fields of [payout close v2](PAYOUT_CLOSE_V2.md).

Test the connector with synthetic exports in the original format, then compare the normalized rows with
the corpus.

## Four sources that must stay independent

| Contract | Comes from | Must not come from |
| --- | --- | --- |
| `ledger` | The system that knows sales, refunds and fees | The payout provider |
| `payouts` | The payout statement of the provider or bank | A calculation from the ledger |
| `receipts` | What the operator reports as funding | |
| `observations` | A node, an indexer or a bank feed that the operator does not control | The operator's own report |

If two of them are derived from one export, the comparison always agrees and proves nothing.

## A token transfer as a receipt

| Field | On an EVM chain |
| --- | --- |
| `network_ref` | The chain ID, compared with the settlement agreement and not only with a name |
| `asset`, `scale` | The token contract decides, not its symbol. `decimals()` is optional in [EIP-20](https://eips.ethereum.org/EIPS/eip-20), so pin the value per contract |
| `receipt_ref` | Chain ID, transaction hash and log index together. One transaction can hold several transfers |
| `amount_minor` | The value of the `Transfer` event, as a decimal string |
| `state` | `confirmed` once your own finality rule is met, otherwise `pending` |

A transfer shows that a wallet received tokens. Which merchant that money belongs to is still open. That
is what `payouts` is for.

## A bank statement as payouts

| Field | In [camt.053 or camt.054](https://www.iso20022.org/iso-20022-message-definitions?search=camt.053) |
| --- | --- |
| `source_id` | `AcctSvcrRef`, the reference given by the bank. `NtryRef` may be unique only within one statement |
| `amount_minor` | `Amt`, converted to the smallest unit of its `Ccy` attribute |
| direction | `CdtDbtInd`. Leave out entries that do not pay merchants |
| status | `Sts`. Use booked entries (`BOOK`) and leave out pending ones (`PDNG`) |
| `merchant_ref` | Your own mapping of accounts to merchants, never the free text of the remittance |

Fields and their use differ between banks and message versions. Check the implementation guide of the
bank.

## Rules for every connector

- Never invent an ID. A row without one gets `source_id: null`, and the result becomes `INCONCLUSIVE`.
- Never convert between assets or scales to make rows comparable.
- Never choose between contradicting rows. Pass both on.
- Keep the original record next to the normalized row, so a finding can be traced back.
- Keep the connector read-only.
