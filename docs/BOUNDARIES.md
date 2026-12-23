# Boundaries

This kit compares synthetic records. It is made for testing other software and must not become the part
of a system that decides about money.

## What the kit does

- Checks that a document follows its contract
- Compares identities and exact amounts
- Explains the result with reason codes, and gives the same answer for the same input every time

It works offline. It has no network client, wallet, key, account, database or upload. The demo page
serves fixed files, stores nothing and keeps no request log. A hosting platform may keep its own.

## What each result does not say

| You see | It does not mean |
| --- | --- |
| `FIXTURE_MATCH`, `ARITHMETIC_MATCH` | that anyone may be paid or a batch may be released |
| `observation: CONFIRMED` | that a receipt is genuine. The fixture says an observer saw it |
| `PRESENT_UNVERIFIED` | that a receipt or an anchor was checked against a chain |
| a matching SHA-256 | that the author of a report is known. It shows that the content is unchanged |
| agreement with the corpus | that an implementation is correct for situations outside it |

The deterministic encoding behind the digests covers the restricted values of these contracts. It is not
a complete [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html) implementation.

## What a production system has to add

- Authenticated sources for the ledger, the payout statement and the receipts
- Its own finality rule for every network it settles on
- A registry of processed identities that outlives a single run
- Rules for exchange rates, reserves, chargebacks and debts carried into later batches
- Authorization by people or systems that are entitled to give it
- Access control, separation of clients, retention periods and monitoring

## Real records

Keep them out of this repository, its issues and the demo. The payout-close contracts refuse documents
that are not marked as synthetic or that name a real network. The order-level contract accepts
`"synthetic": false` for use on your own machine. Its reports then contain your references and amounts,
so treat them like the records themselves. Hashing a short or guessable identifier does not hide it.
