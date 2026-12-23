// Many inputs in one process: one Base64 line in, one JSON line out. Used by tools/cross_check.py.

import { createInterface } from "node:readline";
import { evaluate } from "./evaluate.mjs";
import { Rejected } from "./lib/contract.mjs";

for await (const line of createInterface({ input: process.stdin })) {
  let answer;
  try {
    answer = evaluate(Buffer.from(line, "base64"));
  } catch (error) {
    if (!(error instanceof Rejected)) throw error;
    answer = { rejected: true };
  }
  process.stdout.write(JSON.stringify(answer) + "\n");
}
