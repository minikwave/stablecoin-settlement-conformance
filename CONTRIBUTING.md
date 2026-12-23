# Contributing

Thank you for taking the time. Two kinds of contributions help most: a situation the corpus does not
cover yet, and an implementation in another language.

**Never attach real settlement records**, not even with names removed. Rebuild the situation with invented
merchants, IDs and round amounts.

## Before you open a pull request

You need Python 3.10 or later, Node.js 22 or later and `make`.

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
make check
```

`make check` runs the linter, the tests, the comparison of both implementations and the planted mistakes.
There is no hosted CI, so please paste its last lines into the pull request.

`make test` runs the tests with nothing but the standard library.

## Add a case

1. Describe the situation in [`tools/cases_v2.py`](tools/cases_v2.py): what happened, in one or two
   sentences, and what changes compared with the simplest batch.
2. Write the label yourself: verdict, reason codes, totals and the amounts of each merchant. Decide from
   [the rules](docs/PAYOUT_CLOSE_V2.md), before you run anything.
3. Run `make corpus docs`, then `make check`. If the oracle disagrees with your label, one of the two is
   wrong or the document is unclear. Say which in the pull request.
4. If the case guards against a typical mistake, add that mistake to
   [`tools/mutation_check.py`](tools/mutation_check.py).

A published input never changes. Rules that would change an existing report need a new contract version.

## Add an implementation

Put it in `implementations/<language>` with a short README, or link to your own repository in an issue.
Write it from the documents. If something could only be settled by reading the Python code, the document
has a gap, and we would like to know about it.

## License of contributions

Contributions are accepted under the [Apache License 2.0](LICENSE), as described in its section 5. Submit
only work that is yours to give.
