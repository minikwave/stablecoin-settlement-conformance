PYTHON ?= python3

.PHONY: check test demo corpus docs

# Everything a change has to pass. Needs Node.js 22 or later and: pip install -e ".[dev]"
check:
	@$(PYTHON) -c "import jsonschema, mypy" || (echo 'run: pip install -e ".[dev]"' && exit 1)
	@node --version
	ruff check .
	ruff format --check .
	mypy
	$(PYTHON) tools/build_corpus.py --check
	$(PYTHON) tools/build_docs.py --check
	$(PYTHON) -m unittest discover -s tests
	$(PYTHON) tools/mutation_check.py
	$(PYTHON) tools/cross_check.py --count 20000
	$(PYTHON) -m settlement_evidence conformance --require full -- node implementations/node/evaluate.mjs

# The standard library is enough. Tests that need Node.js or jsonschema are skipped.
test:
	$(PYTHON) -m unittest discover -s tests

demo:
	$(PYTHON) -m settlement_evidence.demo

corpus:
	$(PYTHON) tools/build_corpus.py

docs:
	$(PYTHON) tools/build_docs.py
