# Node.js implementation

A second implementation of all three contracts, written from the documents in [`docs/`](../../docs)
and not from the Python oracle. If the two ever disagree, a document is unclear or one of them is
wrong.

It needs Node.js 22 or later and no packages.

```sh
node implementations/node/evaluate.mjs < corpus/inputs/payout-close-v2/fees-netted.json
python -m settlement_evidence conformance --require full -- node implementations/node/evaluate.mjs
python tools/cross_check.py --count 20000 --seed 1
```

The last command compares both implementations on random inputs. `evaluate-lines.mjs` exists for it.

The same team maintains both, so their agreement shows that the documents can be implemented twice.
It is no substitute for an implementation from outside. If you write one, please
[tell us](../../CONTRIBUTING.md#add-an-implementation).
