import { Actor, HttpAgent } from "@icp-sdk/core/agent";
import { idlFactory } from "declarations/token_backend/token_backend.did.js";
import { browser } from "$app/environment";
import { resolveConfig } from "./config.js";

export const config = resolveConfig({
  ids: globalThis.__CANISTER_IDS,
  built: __TOKEN_BACKEND__,
  location: browser ? window.location : new URL("http://localhost/"),
});

/** The ledger, called as `identity` (anonymous without one). */
export function ledgerAs(identity) {
  const agent = HttpAgent.createSync({ ...config.agentOptions, ...(identity ? { identity } : {}) });
  return Actor.createActor(idlFactory, { agent, canisterId: config.backend });
}

function noLedger() {
  return new Proxy({}, { get: () => () => Promise.reject(new Error("This page has no ledger set")) });
}

export const backend = browser && config.backend ? ledgerAs() : noLedger();

/** The token's name, symbol, decimals, fee and supply. get_token_info has the first three fixed at SMPL's. */
export async function tokenInfo() {
  const [name, symbol, decimals, fee, total_supply] = await Promise.all([
    backend.icrc1_name(),
    backend.icrc1_symbol(),
    backend.icrc1_decimals(),
    backend.icrc1_fee(),
    backend.icrc1_total_supply(),
  ]);
  return { name, symbol, decimals, fee, total_supply };
}
