// Written from docs/PAYOUT_CLOSE_V2.md. The step numbers are the ones used there.

import { allEqual, anything, ascii, groupBy, is, list, minor, minus, money, record, sum } from "./contract.mjs";

export const SCHEMA = "payout-close-fixture/v2";

const BLOCK = new Set([
  "ASSET_OR_SCALE_MISMATCH",
  "CONFLICTING_RECORD",
  "MERCHANT_ALLOCATION_MISMATCH",
  "NEGATIVE_EXPECTED_AMOUNT",
  "NETWORK_REF_MISMATCH",
  "RECEIPT_OBSERVATION_CONFLICT",
  "RECEIPT_OVER_ALLOCATED",
  "UNKNOWN_MERCHANT",
  "UNKNOWN_RECEIPT",
]);
const HARMLESS = new Set(["EXACT_DUPLICATE_IGNORED"]);

function check(doc) {
  record(doc, {
    schema: is.exactly(SCHEMA),
    synthetic: is.exactly(true),
    case_id: is.id,
    close: anything,
    receipts: anything,
    observations: anything,
    ledger: anything,
    payouts: anything,
  });
  record(doc.close, {
    batch_ref: is.id,
    operator_ref: is.id,
    network_ref: is.fixtureNetwork,
    asset: is.asset,
    scale: is.scale,
  });
  list(doc.receipts, 1, 100, { receipt_ref: is.id, network_ref: is.fixtureNetwork, ...money });
  list(doc.observations, 0, 500, {
    observer_ref: is.id,
    receipt_ref: is.id,
    network_ref: is.fixtureNetwork,
    ...money,
    state: is.oneOf("confirmed", "pending"),
  });
  const row = { source_id: is.idOrNull, merchant_ref: is.id, batch_ref: is.id, ...money };
  list(doc.ledger, 1, 10_000, { ...row, kind: is.oneOf("charge", "refund", "fee") });
  list(doc.payouts, 0, 10_000, { ...row, receipt_ref: is.id });
}

export function payoutCloseV2(doc) {
  check(doc);
  const { close, observations } = doc;
  const findings = new Map();
  const report = (code, subject, ref) => findings.set(`${code} ${subject} ${ref}`, { code, subject, ref });
  const inUnit = (row) => row.asset === close.asset && row.scale === close.scale;
  const inBatch = (row) => row.batch_ref === close.batch_ref;
  let duplicates = 0;

  // Steps 1 and 2. A group is kept as one row, or dropped as a whole.
  function settleGroup(rows, subject, ref) {
    if (!allEqual(rows)) {
      report("CONFLICTING_RECORD", subject, ref);
      return false;
    }
    if (rows.length > 1) {
      report("EXACT_DUPLICATE_IGNORED", subject, ref);
      duplicates += rows.length - 1;
    }
    return true;
  }

  function settle(rows, subject) {
    const kept = [];
    const dropped = [];
    for (const [id, group] of groupBy(rows, (row) => row.source_id)) {
      const mine = group.filter(inBatch);
      if (mine.length === 0) continue;
      if (id === null) {
        for (const row of mine) report("MISSING_SOURCE_ID", subject, row.merchant_ref);
        dropped.push(...mine);
      } else if (!settleGroup(group, subject, id)) {
        dropped.push(...mine);
      } else if (!inUnit(group[0])) {
        report("ASSET_OR_SCALE_MISMATCH", subject, id);
        dropped.push(group[0]);
      } else {
        kept.push(group[0]);
      }
    }
    return { kept, dropped };
  }

  const receiptGroups = [...groupBy(doc.receipts, (row) => row.receipt_ref)].sort(([a], [b]) => ascii(a, b));
  const receipts = receiptGroups.filter(([ref, rows]) => settleGroup(rows, "receipt", ref)).map(([, rows]) => rows[0]);
  const ledger = settle(doc.ledger, "ledger");
  const payouts = settle(doc.payouts, "payout");

  // Step 3.
  const refs = [...new Set([...ledger.kept, ...ledger.dropped].map((row) => row.merchant_ref))].sort(ascii);
  if (refs.length === 0) report("EMPTY_BATCH", "ledger", close.batch_ref);

  const merchants = refs.map((ref) => {
    const isMine = (row) => row.merchant_ref === ref;
    const paidRows = payouts.kept.filter(isMine);
    const owed = ledger.dropped.some(isMine)
      ? null
      : sum(ledger.kept.filter(isMine), (row) => BigInt(row.amount_minor) * (row.kind === "charge" ? 1n : -1n));
    const paid = payouts.dropped.some(isMine) ? null : sum(paidRows);
    const difference = minus(owed, paid);
    if (owed !== null && owed < 0n) report("NEGATIVE_EXPECTED_AMOUNT", "merchant", ref);
    else if (difference !== null && difference !== 0n)
      report(paidRows.length ? "MERCHANT_ALLOCATION_MISMATCH" : "MISSING_MERCHANT_ALLOCATION", "merchant", ref);
    return { ref, owed, paid, difference };
  });

  for (const row of payouts.kept) {
    if (!refs.includes(row.merchant_ref)) report("UNKNOWN_MERCHANT", "payout", row.source_id);
    if (!receiptGroups.some(([ref]) => ref === row.receipt_ref)) report("UNKNOWN_RECEIPT", "payout", row.source_id);
  }

  // Step 4.
  function observe(receipt) {
    const ref = receipt.receipt_ref;
    const seen = observations.filter((row) => row.receipt_ref === ref && row.observer_ref !== close.operator_ref);
    if (seen.length === 0) {
      report("MISSING_INDEPENDENT_OBSERVATION", "receipt", ref);
      return "MISSING";
    }
    const agrees = (row) =>
      ["network_ref", "asset", "scale", "amount_minor"].every((key) => row[key] === receipt[key]);
    if (!seen.every(agrees)) {
      report("RECEIPT_OBSERVATION_CONFLICT", "receipt", ref);
      return "CONFLICT";
    }
    if (seen.some((row) => row.state === "confirmed")) return "CONFIRMED";
    report("RECEIPT_NOT_CONFIRMED", "receipt", ref);
    return "PENDING";
  }

  const checkedReceipts = receipts.map((receipt) => {
    const ref = receipt.receipt_ref;
    const cites = (row) => row.receipt_ref === ref;
    if (!inUnit(receipt)) report("ASSET_OR_SCALE_MISMATCH", "receipt", ref);
    if (receipt.network_ref !== close.network_ref) report("NETWORK_REF_MISMATCH", "receipt", ref);
    const amount = inUnit(receipt) ? BigInt(receipt.amount_minor) : null;
    const allocated = payouts.dropped.some(cites) ? null : sum(payouts.kept.filter(cites));
    const left = minus(amount, allocated);
    if (left !== null && left < 0n) report("RECEIPT_OVER_ALLOCATED", "receipt", ref);
    if (left !== null && left > 0n) report("RECEIPT_NOT_FULLY_ALLOCATED", "receipt", ref);
    return { ref, amount, allocated, left, observation: observe(receipt) };
  });

  // Step 5.
  const total = (amounts) => (amounts.includes(null) ? null : amounts.reduce((a, b) => a + b, 0n));
  const receiptTotal = receipts.length < receiptGroups.length ? null : total(checkedReceipts.map((r) => r.amount));
  const expectedTotal = total(merchants.map((m) => m.owed));
  const totalOnly =
    receiptTotal === null || expectedTotal === null
      ? "NOT_COMPARABLE"
      : receiptTotal === expectedTotal
        ? "MATCH"
        : "MISMATCH";

  // Step 6.
  const found = [...findings.values()].sort(
    (a, b) => ascii(a.code, b.code) || ascii(a.subject, b.subject) || ascii(a.ref, b.ref),
  );
  const codes = [...new Set(found.map((finding) => finding.code))];
  const verdict = codes.some((code) => BLOCK.has(code))
    ? "BLOCK"
    : codes.every((code) => HARMLESS.has(code))
      ? "FIXTURE_MATCH"
      : "INCONCLUSIVE";

  return {
    schema: "payout-close-report/v2",
    case_id: doc.case_id,
    batch_ref: close.batch_ref,
    asset: close.asset,
    scale: close.scale,
    merchant_aware_check: verdict,
    total_only_check: totalOnly,
    reason_codes: codes,
    findings: found,
    merchants: merchants.map((m) => ({
      merchant_ref: m.ref,
      expected_minor: minor(m.owed),
      allocated_minor: minor(m.paid),
      difference_minor: minor(m.difference),
    })),
    receipts: checkedReceipts.map((r) => ({
      receipt_ref: r.ref,
      amount_minor: minor(r.amount),
      allocated_minor: minor(r.allocated),
      unallocated_minor: minor(r.left),
      observation: r.observation,
    })),
    receipt_total_minor: minor(receiptTotal),
    expected_total_minor: minor(expectedTotal),
    exact_duplicates_ignored: duplicates,
    receipt_authentication: "NOT_PERFORMED",
    production_authorization: false,
  };
}
