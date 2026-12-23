#!/usr/bin/env node
// Reads one input on stdin and writes its report on stdout.
// Exit code 0: report written. 65: the input breaks its contract.

import { realpathSync } from "node:fs";
import { buffer } from "node:stream/consumers";
import { fileURLToPath } from "node:url";
import { parse, reject, Rejected } from "./lib/contract.mjs";
import { orderEvidenceV1, SCHEMA as ORDER_V1 } from "./lib/order-evidence-v1.mjs";
import { payoutCloseV1, SCHEMA as CLOSE_V1 } from "./lib/payout-close-v1.mjs";
import { payoutCloseV2, SCHEMA as CLOSE_V2 } from "./lib/payout-close-v2.mjs";

const contracts = new Map([
  [ORDER_V1, orderEvidenceV1],
  [CLOSE_V1, payoutCloseV1],
  [CLOSE_V2, payoutCloseV2],
]);

export function evaluate(bytes) {
  const doc = parse(bytes);
  const contract = contracts.get(doc?.schema) ?? reject("unsupported schema");
  return contract(doc);
}

const startedDirectly = process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url);

if (startedDirectly) {
  try {
    console.log(JSON.stringify(evaluate(await buffer(process.stdin)), null, 2));
  } catch (error) {
    if (!(error instanceof Rejected)) throw error;
    console.error(`INPUT_REJECTED: ${error.message}`);
    process.exitCode = 65;
  }
}
