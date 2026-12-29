/** A typed amount ("12.5") in the token's smallest unit; null unless it is above 0 and the token can hold it. */
export function parseAmount(text, decimals) {
  const typed = /^(\d*)(?:\.(\d*))?$/.exec(String(text ?? "").trim());
  if (!typed) return null;
  const fraction = (typed[2] || "").replace(/0+$/, "");
  if (fraction.length > decimals) return null;
  const units = BigInt(typed[1] + fraction.padEnd(decimals, "0"));
  return units > 0n ? units : null;
}

/** An amount in the smallest unit as people read it, exact: 1250000000n with 8 decimals is "12.5". */
export function formatUnits(units, decimals) {
  const digits = BigInt(units).toString().padStart(decimals + 1, "0");
  const whole = BigInt(digits.slice(0, digits.length - decimals)).toLocaleString("en-US");
  const fraction = digits.slice(digits.length - decimals).replace(/0+$/, "");
  return fraction ? `${whole}.${fraction}` : whole;
}
