// Rules that all three contracts share: strict JSON, field checks, exact amounts, stable encoding.

export class Rejected extends Error {}

export function reject(why) {
  throw new Rejected(why);
}

const MAX_BYTES = 2_000_000;

/** UTF-8 JSON without repeated keys and without fractions or exponents. */
export function parse(bytes) {
  if (bytes.length > MAX_BYTES) reject("input too large");
  let text, value;
  try {
    text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
    value = JSON.parse(text);
  } catch {
    reject("invalid JSON");
  }
  refuseLooseJson(text);
  return value;
}

// JSON.parse keeps the last of two equal keys and turns 1.0 into 1. The text still shows both.
function refuseLooseJson(text) {
  const open = [];
  let previous = "";
  for (const [token] of text.matchAll(/"(?:[^"\\]|\\.)*"|[-\d][-+.\deE]*|[{}[\]:]/g)) {
    if (token === "{") open.push(new Set());
    else if (token === "[") open.push(null);
    else if (token === "}" || token === "]") open.pop();
    else if (token === ":") {
      const key = JSON.parse(previous);
      if (open.at(-1).has(key)) reject("repeated key");
      open.at(-1).add(key);
    } else if (token[0] !== '"' && !/^-?\d+$/.test(token)) reject("number is not a plain integer");
    previous = token;
  }
}

// --- field checks ---------------------------------------------------------------------------------

const matches = (pattern) => (value) => typeof value === "string" && pattern.test(value);

export const is = {
  id: matches(/^[A-Za-z0-9_.:/-]{1,128}$/),
  asset: matches(/^[A-Z0-9]{2,12}$/),
  amount: matches(/^(?:0|[1-9][0-9]{0,37})$/),
  fixtureNetwork: matches(/^[a-z0-9][a-z0-9-]{0,118}-fixture$/),
  scale: (value) => Number.isInteger(value) && value >= 0 && value <= 18,
  null: (value) => value === null,
  exactly: (wanted) => (value) => value === wanted,
  oneOf: (...options) => (value) => typeof value === "string" && options.includes(value),
};
is.idOrNull = (value) => value === null || is.id(value);

/** The value has exactly the listed keys, and each one passes its check. */
export function record(value, checks) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) reject("object expected");
  const keys = Object.keys(value);
  if (keys.length !== Object.keys(checks).length) reject("unexpected or missing field");
  for (const [key, check] of Object.entries(checks)) {
    if (!Object.hasOwn(value, key) || !check(value[key])) reject(`${key} is missing or invalid`);
  }
  return value;
}

export function list(value, least, most, checks) {
  if (!Array.isArray(value) || value.length < least || value.length > most) reject("row count");
  if (checks) for (const row of value) record(row, checks);
  return value;
}

export const anything = () => true;
export const money = { asset: is.asset, scale: is.scale, amount_minor: is.amount };

// --- amounts and encoding ---------------------------------------------------------------------------

export const sum = (rows, amountOf = (row) => BigInt(row.amount_minor)) =>
  rows.reduce((total, row) => total + amountOf(row), 0n);

/** An unknown amount stays unknown: null goes in, null comes out. */
export const minus = (a, b) => (a === null || b === null ? null : a - b);
export const minor = (amount) => (amount === null ? null : amount.toString());

export function decimal(amount, scale) {
  const digits = (amount < 0n ? -amount : amount).toString().padStart(scale + 1, "0");
  const cut = digits.length - scale;
  return (amount < 0n ? "-" : "") + digits.slice(0, cut) + (scale ? "." + digits.slice(cut) : "");
}

/** Sorted keys, no spaces, ASCII only. */
export function encode(value) {
  if (Array.isArray(value)) return `[${value.map(encode).join(",")}]`;
  if (value !== null && typeof value === "object") {
    const fields = Object.keys(value).sort().map((key) => `${encode(key)}:${encode(value[key])}`);
    return `{${fields.join(",")}}`;
  }
  return JSON.stringify(value).replace(
    /[\u007f-\uffff]/g,
    (character) => "\\u" + character.charCodeAt(0).toString(16).padStart(4, "0"),
  );
}

export const groupBy = (rows, keyOf) => Map.groupBy(rows, keyOf);
export const allEqual = (rows) => rows.every((row) => encode(row) === encode(rows[0]));
export const ascii = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
export const byEncoding = (rows) =>
  rows
    .map((row) => [encode(row), row])
    .sort(([a], [b]) => ascii(a, b))
    .map(([, row]) => row);
