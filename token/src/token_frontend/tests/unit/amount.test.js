import { describe, expect, it } from "vitest";
import { formatUnits, parseAmount } from "../../src/lib/amount.js";

describe("parseAmount", () => {
  it.each([
    ["1000", 8, 100_000_000_000n],
    [" 12.5 ", 8, 1_250_000_000n],
    [".5", 2, 50n],
    ["3.", 2, 300n],
    ["0.10000000000", 1, 1n],
    ["0.07", 8, 7_000_000n],
    ["123456789012345678.12345678", 8, 12_345_678_901_234_567_812_345_678n],
    ["7", 0, 7n],
  ])("reads %s with %i decimals", (text, decimals, units) => expect(parseAmount(text, decimals)).toBe(units));

  it.each(["", ".", "0", "0.00", "-1", "1,5", "1e3", "abc", "0.123456789", undefined])("refuses %s", (text) =>
    expect(parseAmount(text, 8)).toBeNull());
});

describe("formatUnits", () => {
  it.each([
    [100_000_000_000n, 8, "1,000"],
    [1_250_000_000n, 8, "12.5"],
    [1n, 8, "0.00000001"],
    [0n, 8, "0"],
    [10_000, 8, "0.0001"],
    [7n, 0, "7"],
    [12_345_678_901_234_567_812_345_678n, 8, "123,456,789,012,345,678.12345678"],
  ])("shows %s with %i decimals", (units, decimals, text) => expect(formatUnits(units, decimals)).toBe(text));
});
