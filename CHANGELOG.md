# Changelog

## 0.4.0

First public version. The starter became a test suite for other implementations.

### Added

- Payout-close contract v2: several receipts, split payouts, refunds in later batches, independent
  observation of receipts, contradicting and unidentified rows, other assets, scales and networks
- 38 payout-close v2 cases and 18 inputs that must be rejected, with answers written separately from the oracle
- A manifest with file hashes, a registry of reason codes in English and Korean, and JSON Schemas for
  every document
- `conformance`, which tests any program or a folder of reports
- A second implementation in Node.js, a comparison of both on random inputs, and 36 planted mistakes that
  the corpus has to notice

### Changed

- The fixtures moved to `corpus/`. The nine inputs of 0.3 are unchanged, byte for byte
- The demo page keeps match, difference, blocked and unclear apart and is available in Korean
- A rejected input ends with exit code 65 instead of 2

### Fixed

- `verify` stopped with a traceback when a report contained a number too large for JSON
- Input in UTF-16 and numbers such as `6.0` are now refused, as the contracts say
- As the first process of a container, the demo ignored the request to stop

## 0.3.0

Starter with the order-level comparison, payout-close contract v1, nine fixtures and 35 tests. It was not
published.
