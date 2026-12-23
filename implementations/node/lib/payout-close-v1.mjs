// Written from docs/PAYOUT_CLOSE_V1.md.

import { anything, ascii, decimal, is, list, minor, money, record, reject, sum } from "./contract.mjs";

export const SCHEMA = "payout-close-fixture/v1";

export function payoutCloseV1(doc) {
  record(doc, {
    schema: is.exactly(SCHEMA),
    synthetic: is.exactly(true),
    case_id: is.id,
    receipt: anything,
    merchant_ledger: anything,
    allocation: anything,
  });
  const receipt = record(doc.receipt, {
    fixture_ref: is.id,
    network_hint: is.exactly("paychain-testnet-fixture"),
    ...money,
  });
  const ledger = list(doc.merchant_ledger, 1, 1_000, {
    merchant_ref: is.id,
    gross_minor: is.amount,
    prior_refund_minor: is.amount,
  });
  const rows = doc.allocation ?? [];
  list(rows, 0, 1_000, { merchant_ref: is.id, receipt_ref: is.id, amount_minor: is.amount });

  const net = (row) => BigInt(row.gross_minor) - BigInt(row.prior_refund_minor);
  const owed = new Map(ledger.map((row) => [row.merchant_ref, net(row)]));
  const paid = new Map(rows.map((row) => [row.merchant_ref, BigInt(row.amount_minor)]));
  if (owed.size < ledger.length || paid.size < rows.length) reject("merchant listed twice");

  const receiptTotal = BigInt(receipt.amount_minor);
  const balances = sum(ledger, net) === receiptTotal;
  const merchants = [...owed.keys()].sort(ascii);

  const blocking = {
    NEGATIVE_EXPECTED_AMOUNT: ledger.some((row) => net(row) < 0n),
    OMNIBUS_TOTAL_MISMATCH: !balances,
    ALLOCATION_RECEIPT_MISMATCH: rows.some((row) => row.receipt_ref !== receipt.fixture_ref),
    UNKNOWN_MERCHANT: rows.some((row) => !owed.has(row.merchant_ref)),
    ALLOCATION_TOTAL_MISMATCH: doc.allocation !== null && sum(rows) !== receiptTotal,
    MERCHANT_ALLOCATION_MISMATCH: merchants.some((ref) => paid.has(ref) && paid.get(ref) !== owed.get(ref)),
  };
  const reasons = Object.keys(blocking).filter((code) => blocking[code]);
  const missing = merchants.some((ref) => !paid.has(ref));
  const verdict = reasons.length ? "BLOCK" : missing ? "INCONCLUSIVE" : "FIXTURE_MATCH";
  if (missing) reasons.push("MISSING_MERCHANT_ALLOCATION");

  return {
    schema: "payout-close-report/v1",
    case_id: doc.case_id,
    asset: receipt.asset,
    scale: receipt.scale,
    receipt_fixture_ref: receipt.fixture_ref,
    receipt_amount_display: decimal(receiptTotal, receipt.scale),
    total_only_check: balances ? "MATCH" : "MISMATCH",
    merchant_aware_check: verdict,
    reason_codes: reasons.sort(ascii),
    merchants: merchants.map((ref) => ({
      merchant_ref: ref,
      expected_minor: minor(owed.get(ref)),
      allocated_minor: minor(paid.get(ref) ?? null),
    })),
    receipt_authentication: "NOT_PERFORMED",
    production_authorization: false,
  };
}
