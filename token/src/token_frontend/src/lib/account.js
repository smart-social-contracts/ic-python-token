import { Principal } from "@icp-sdk/core/principal";

/** The ICRC-1 account of a principal and, for an invoice, its subaccount in hexadecimal. Throws what is wrong. */
export function parseAccount(owner, subaccountHex = "") {
  let principal;
  try {
    principal = Principal.fromText(owner.trim());
  } catch {
    throw new Error("The recipient is not a valid principal");
  }
  const hex = subaccountHex.trim().toLowerCase();
  if (!hex || /^0{64}$/.test(hex)) return { owner: principal, subaccount: [] };
  if (!/^[0-9a-f]{64}$/.test(hex)) throw new Error("A subaccount is 64 hexadecimal characters");
  return { owner: principal, subaccount: [Uint8Array.from(hex.match(/../g), (byte) => parseInt(byte, 16))] };
}

/** The payment a link asks for: ?to=<principal>&subaccount=<hex>&amount=<tokens>. It only fills in the form. */
export function paymentFromLink(search) {
  const params = new URLSearchParams(search);
  return {
    to: params.get("to") || "",
    subaccount: params.get("subaccount") || "",
    amount: params.get("amount") || "",
  };
}

/** Why the ledger refused a transfer, in words. */
export function transferError(error, format) {
  if (error.InsufficientFunds) return `Not enough balance: you have ${format(error.InsufficientFunds.balance)}`;
  if (error.BadFee) return `The fee is now ${format(error.BadFee.expected_fee)}: reload the page`;
  return `The ledger refused the transfer (${Object.keys(error)[0]})`;
}
