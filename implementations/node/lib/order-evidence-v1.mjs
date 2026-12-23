// Written from docs/ORDER_EVIDENCE_V1.md.

import { createHash } from "node:crypto";
import {
  allEqual, anything, ascii, byEncoding, decimal, encode, groupBy, is, list, minor, money, record, reject, sum,
} from "./contract.mjs";

export const SCHEMA = "settlement-evidence/v1";

const SOURCE = {
  charge: "order_ledger",
  refund: "order_ledger",
  fee: "order_ledger",
  payout: "payout_statement",
  receipt: "paychain_fixture",
  anchor: "paychain_fixture",
};
const MONEY_KINDS = ["charge", "refund", "fee", "payout"];
const HARMLESS = new Set(["NO_FIXTURE_RECEIPT", "EXACT_DUPLICATE_IGNORED"]);

const sha256 = (value) => createHash("sha256").update(encode(value)).digest("hex");

function check(doc) {
  record(doc, {
    schema: is.exactly(SCHEMA),
    synthetic: (value) => typeof value === "boolean",
    orders: anything,
    records: anything,
  });
  list(doc.orders, 1, 1_000, { id: is.id, asset: is.asset, scale: is.scale });
  if (new Set(doc.orders.map((order) => order.id)).size < doc.orders.length) reject("order listed twice");
  const empty = { asset: is.null, scale: is.null, amount_minor: is.null };
  for (const row of list(doc.records, 0, 10_000)) {
    const kind = Object.hasOwn(SOURCE, String(row?.kind)) ? row.kind : reject("unknown kind");
    record(row, {
      source: is.exactly(SOURCE[kind]),
      id: is.idOrNull,
      order_ref: is.idOrNull,
      kind: is.oneOf(kind),
      ...(MONEY_KINDS.includes(kind) ? money : empty),
    });
  }
}

export function orderEvidenceV1(doc) {
  check(doc);
  const orders = doc.orders.toSorted((a, b) => ascii(a.id, b.id));
  const reasons = new Map(orders.map((order) => [order.id, new Set()]));
  const kept = new Map(orders.map((order) => [order.id, []]));
  const unresolved = [];
  let duplicates = 0;

  // Step 1.
  for (const row of doc.records) {
    if (!reasons.has(row.order_ref))
      unresolved.push({ source: row.source, id: row.id, reason: "UNMATCHED_ORDER_REF" });
    if (row.id === null) {
      unresolved.push({ source: row.source, id: null, reason: "MISSING_SOURCE_ID" });
      reasons.get(row.order_ref)?.add("MISSING_SOURCE_ID");
    }
  }
  const identified = doc.records.filter((row) => row.id !== null);
  for (const rows of groupBy(identified, (row) => `${row.source} ${row.id}`).values()) {
    const [first] = rows;
    if (!allEqual(rows)) {
      unresolved.push({ source: first.source, id: first.id, reason: "CONFLICTING_RECORD" });
      for (const row of rows) reasons.get(row.order_ref)?.add("CONFLICTING_RECORD");
      continue;
    }
    duplicates += rows.length - 1;
    if (rows.length > 1) reasons.get(first.order_ref)?.add("EXACT_DUPLICATE_IGNORED");
    kept.get(first.order_ref)?.push(first);
  }

  const result = {
    schema: "settlement-evidence/v1/report",
    synthetic: doc.synthetic,
    input_sha256: sha256({ schema: SCHEMA, synthetic: doc.synthetic, orders, records: byEncoding(doc.records) }),
    canonicalization: "restricted deterministic JSON v1 (not RFC8785)",
    exact_duplicates_ignored: duplicates,
    unresolved_records: byEncoding(unresolved),
    orders: orders.map((order) => summarize(order, kept.get(order.id), reasons.get(order.id), unresolved.length > 0)),
    payment_authorization: false,
    note: "Arithmetic comparison only; no source authentication or final settlement.",
  };
  return { ...result, report_sha256: sha256(result) };
}

// Steps 2 and 3.
function summarize({ id, asset, scale }, rows, why, somethingUnresolved) {
  const amounts = rows.filter((row) => MONEY_KINDS.includes(row.kind));
  const usable = amounts.filter((row) => row.asset === asset && row.scale === scale);
  const of = (kind) => usable.filter((row) => row.kind === kind);
  const has = (kind) => rows.some((row) => row.kind === kind);
  const parts = Object.fromEntries(MONEY_KINDS.map((kind) => [kind, sum(of(kind))]));
  const expected = parts.charge - parts.refund - parts.fee;
  const difference = expected - parts.payout;

  if (usable.length < amounts.length) why.add("ASSET_OR_SCALE_MISMATCH");
  if (of("charge").length === 0) why.add("MISSING_CHARGE");
  if (of("charge").length > 1) why.add("MULTIPLE_CHARGES");
  if (expected < 0n) why.add("ADJUSTMENTS_EXCEED_CHARGE");
  if (of("payout").length === 0) why.add("MISSING_PAYOUT_STATEMENT");
  if (!has("receipt")) why.add("NO_FIXTURE_RECEIPT");
  if (has("anchor") && !has("receipt")) why.add("ANCHOR_WITHOUT_RECEIPT");
  if (somethingUnresolved) why.add("UNRESOLVED_INPUT_RECORDS");

  let status = "ARITHMETIC_MATCH";
  if ([...why].some((code) => !HARMLESS.has(code))) status = "REVIEW";
  else if (difference !== 0n) {
    status = "DIFFERENCE";
    why.add("PAYOUT_DIFFERENCE");
  }

  const presence = (kind) => (has(kind) ? "PRESENT_UNVERIFIED" : "ABSENT");
  return {
    order_id: id,
    asset,
    scale,
    status,
    expected_minor: minor(expected),
    observed_minor: minor(parts.payout),
    difference_minor: minor(difference),
    expected_display: decimal(expected, scale),
    observed_display: decimal(parts.payout, scale),
    difference_display: decimal(difference, scale),
    components_minor: Object.fromEntries(MONEY_KINDS.map((kind) => [kind, minor(parts[kind])])),
    reasons: [...why].sort(ascii),
    source_refs: byEncoding(rows.map((row) => ({ source: row.source, id: row.id, kind: row.kind }))),
    fixture_receipt_status: presence("receipt"),
    fixture_anchor_status: presence("anchor"),
    payout_status: of("payout").length ? "STATEMENT_PRESENT_UNVERIFIED" : "NO_STATEMENT",
    finality: "NOT_ESTABLISHED",
  };
}
