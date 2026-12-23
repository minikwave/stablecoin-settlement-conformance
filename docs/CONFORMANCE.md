# Test an implementation

The runner feeds every case of the corpus to an implementation and compares the answers with the
expected reports. It does not care how the implementation works or in which language it is written.

## As a command

```sh
python -m settlement_evidence conformance -- your-program --its-options
```

Everything after `--` is started once per case, without a shell.

| | |
| --- | --- |
| stdin | One input document. Its `schema` field says which contract applies |
| stdout | One report, as UTF-8 JSON |
| exit code 0 | The report was written |
| exit code 65 | The input breaks its contract and gets no report |
| any other exit code | Counts as a failure |

65 is `EX_DATAERR` in `sysexits.h`. Codes 1 and 2 are not used for rejections because crashed programs
often end with them.

Useful options:

| Option | Effect |
| --- | --- |
| `--contract payout-close-fixture/v2` | Only this contract. Can be repeated |
| `--require full` | Succeed only if every field of every report is identical |
| `--format json` or `--format markdown` | A result to store or to paste |
| `--timeout 30` | Seconds allowed per case. The default is 10 |
| `--corpus path` | Another folder that holds a `manifest.json` |

The runner exits with 0 if the implementation agrees, with 1 if it does not, and with 2 if it could not
run at all.

## As a folder of reports

A SQL job, a notebook or a product may be easier to run on its own. Process every input listed in
[`corpus/manifest.json`](../corpus/manifest.json) and write one file per case, named after its `id`:

```text
results/payout-close-v2/fees-netted.json
results/rejected/payout-close-v2/amount-negative.json
```

A rejected input is written as `{"rejected": true}`. Then:

```sh
python -m settlement_evidence conformance --results results
```

A folder cannot be asked again, so the replay column stays empty.

## What the columns mean

| Column | An answer counts if |
| --- | --- |
| verdict | the verdict is right |
| core | verdict, reason codes and the amounts of each merchant or order are right |
| full | the report is identical in every field |
| replay | the same rows in reverse order give the same report |
| rejects | an invalid input was rejected |

An implementation *agrees* when verdict, core, replay and rejects are complete. This is the level to aim
for. A report of your own with extra or renamed fields can reach it as long as it has these:

- payout close: `merchant_aware_check`, `reason_codes`, and `merchants[]` with `merchant_ref`,
  `expected_minor` and `allocated_minor`
- single orders: `orders[]` with `order_id`, `status`, `reasons`, `expected_minor`, `observed_minor` and
  `difference_minor`

Two more lines matter in practice:

- **closed although it must not close** counts the dangerous errors. An implementation that is wrong here
  lets a wrong payout through.
- **held back although it must close** counts false alarms, which cost people time.

## Common stumbling blocks

- Amounts are strings with up to 38 digits. Use integers of arbitrary size, or `DECIMAL(38,0)` and room
  for the sum. Most JSON parsers turn a bare number into floating point, which is why amounts are never
  bare numbers here.
- A repeated ID is a repeat only if all fields are equal. Otherwise it is a conflict, even when the other
  row belongs to another batch.
- A row that cannot be used makes the totals it belongs to unknown. In SQL, `SUM` skips `NULL`, so this
  has to be written out.
- An inner join between ledger and payouts silently drops merchants without a payout row. It also turns
  an empty batch into a clean one.
- Regular expressions differ. In Python, Java and Ruby `$` also matches before a final line break.

## Publish a result

State the corpus version, the hash of its cases and the level reached, for example:

> Agrees with Stablecoin Settlement Conformance corpus 0.4.0 (`cases_sha256` ...), 65 of 65 cases, core.

`--format json` prints all of it. It includes the command line you used, so hand secrets to your program
through the environment and not as arguments. Passing shows agreement with these synthetic cases. Please
do not call it a certification, an audit or an approval.

## Keep the corpus fixed

Pin a release instead of following the main branch. Published inputs never change. New behaviour arrives
as new cases or as a new contract version, and the manifest records a SHA-256 for every file. The runner
refuses a corpus whose files do not match it. `cases_sha256` covers the ID and both file hashes of every
case, so it names the exact set.
