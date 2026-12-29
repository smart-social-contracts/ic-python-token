import { describe, expect, it } from "vitest";
import { parseAccount, paymentFromLink, transferError } from "../../src/lib/account.js";

const OWNER = "rrkah-fqaaa-aaaaa-aaaaq-cai";
const INVOICE = "00".repeat(30) + "01ff";

describe("parseAccount", () => {
  it("takes a principal alone", () => {
    const account = parseAccount(` ${OWNER} `);
    expect(account.owner.toText()).toBe(OWNER);
    expect(account.subaccount).toEqual([]);
  });

  it("takes an invoice's subaccount, in either case", () => {
    const [bytes] = parseAccount(OWNER, INVOICE.toUpperCase()).subaccount;
    expect(bytes).toHaveLength(32);
    expect([...bytes.slice(30)]).toEqual([1, 255]);
  });

  it("reads the all-zero subaccount as the default account", () =>
    expect(parseAccount(OWNER, "0".repeat(64)).subaccount).toEqual([]));

  it("refuses what is no principal or no subaccount", () => {
    expect(() => parseAccount("nobody")).toThrow("not a valid principal");
    expect(() => parseAccount(OWNER, "01ff")).toThrow("64 hexadecimal");
    expect(() => parseAccount(OWNER, "zz".repeat(32))).toThrow("64 hexadecimal");
  });
});

it("reads the payment a link asks for", () => {
  expect(paymentFromLink(`?to=${OWNER}&subaccount=${INVOICE}&amount=50`)).toEqual({
    to: OWNER,
    subaccount: INVOICE,
    amount: "50",
  });
  expect(paymentFromLink("")).toEqual({ to: "", subaccount: "", amount: "" });
});

it("says why a transfer was refused", () => {
  const format = (units) => `${units} TEST`;
  expect(transferError({ InsufficientFunds: { balance: 3n } }, format)).toContain("you have 3 TEST");
  expect(transferError({ BadFee: { expected_fee: 2n } }, format)).toContain("now 2 TEST");
  expect(transferError({ TemporarilyUnavailable: null }, format)).toContain("TemporarilyUnavailable");
});
