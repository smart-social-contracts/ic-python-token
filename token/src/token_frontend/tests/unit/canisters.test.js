import { afterEach, expect, it, vi } from "vitest";

const createActor = vi.fn();
vi.mock("@icp-sdk/core/agent", () => ({
  Actor: { createActor },
  HttpAgent: { createSync: (options) => options },
}));

afterEach(() => {
  vi.resetModules();
  createActor.mockReset();
  delete globalThis.__CANISTER_IDS;
});

it("reads the token's own name and symbol from the ledger's standard calls", async () => {
  globalThis.__CANISTER_IDS = { token_backend: "own" };
  const answers = { name: "Test money", symbol: "TEST", decimals: 8, fee: 10_000n, total_supply: 5n };
  createActor.mockReturnValue(
    Object.fromEntries(Object.entries(answers).map(([key, value]) => [`icrc1_${key}`, async () => value])),
  );
  const { ledgerAs, tokenInfo } = await import("../../src/lib/canisters.js");
  expect(await tokenInfo()).toEqual(answers);
  ledgerAs("me");
  expect(createActor.mock.calls.map(([, options]) => [options.canisterId, options.agent.identity])).toEqual([
    ["own", undefined],
    ["own", "me"],
  ]);
});

it("says so when the page has no ledger", async () => {
  const { tokenInfo } = await import("../../src/lib/canisters.js");
  await expect(tokenInfo()).rejects.toThrow("no ledger set");
  expect(createActor).not.toHaveBeenCalled();
});
