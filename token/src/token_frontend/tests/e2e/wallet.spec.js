import { expect, test } from "@playwright/test";
import { Actor, HttpAgent } from "@icp-sdk/core/agent";
import { Principal } from "@icp-sdk/core/principal";
import { idlFactory } from "../../../declarations/token_backend/token_backend.did.js";

const REALM = "ryjl3-tyaaa-aaaaa-aaaba-cai";
const INVOICE = "00".repeat(31) + "2a";
const { TOKEN_BACKEND, OTHER_BACKEND, NETWORK_URL } = process.env;

/** What an account holds, asked of the ledger itself. */
async function held(owner, subaccount) {
  const agent = await HttpAgent.create({ host: NETWORK_URL, shouldFetchRootKey: true });
  const ledger = Actor.createActor(idlFactory, { agent, canisterId: TOKEN_BACKEND });
  return ledger.icrc1_balance_of({
    owner: Principal.fromText(owner),
    subaccount: subaccount ? [Uint8Array.from(Buffer.from(subaccount, "hex"))] : [],
  });
}

/** Signs in as a new person. The local Internet Identity asks for a number in a prompt, in place of a passkey. */
async function signIn(page) {
  const opened = page.waitForEvent("popup");
  await page.getByRole("button", { name: "Sign in with Internet Identity" }).click();
  const popup = await opened;
  popup.on("dialog", (prompt) => prompt.accept(String(Date.now() % 1_000_000)));
  await popup.getByRole("button", { name: "Create", exact: true }).click();
  await popup.getByRole("button", { name: "Create with passkey" }).click();
  await popup.getByRole("textbox").fill("Test person");
  await popup.getByRole("button", { name: "Create identity" }).click();
  await popup.getByRole("button", { name: "Continue", exact: true }).click();
}

test("a person signs in, mints test money and pays an invoice from its link", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Test money Dashboard/ })).toBeVisible();
  await expect(page.getByText("TEST has no real value")).toBeVisible();

  await signIn(page);
  await expect(page.getByTestId("balance")).toHaveText("0 TEST");
  const me = await page.getByTestId("principal").innerText();

  await page.getByRole("button", { name: "Mint" }).click();
  await expect(page.getByRole("status")).toHaveText("Minted 1,000 TEST");
  await expect(page.getByTestId("balance")).toHaveText("1,000 TEST");
  expect(await held(me)).toBe(100_000_000_000n);

  const before = await held(REALM, INVOICE);
  await page.goto(`/?to=${REALM}&subaccount=${INVOICE}&amount=50`);
  await expect(page.getByTestId("balance")).toHaveText("1,000 TEST");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("status")).toContainText("Sent 50 TEST");
  await expect(page.getByTestId("balance")).toHaveText("949.9999 TEST");
  expect((await held(REALM, INVOICE)) - before).toBe(5_000_000_000n);
  expect(await held(me)).toBe(94_999_990_000n);
  await expect(page).toHaveURL("/");

  await page.getByLabel("Subaccount").fill("");
  await page.getByLabel("To (principal)").fill(REALM);
  await page.getByLabel("Amount to send").fill("5000");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("alert")).toHaveText("Not enough balance: you have 949.9999 TEST");

  await page.getByRole("link", { name: /View All/ }).click();
  await expect(page.getByText("1,000 TEST").first()).toBeVisible();
  await expect(page.getByText("SMPL")).toHaveCount(0);

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in with Internet Identity" })).toBeVisible();
});

test("a link to another ledger can be looked at, not signed in to", async ({ page }) => {
  await page.goto(`/?backend=${OTHER_BACKEND}&to=${REALM}&amount=1`);
  await expect(page.getByRole("heading", { name: /Other token Dashboard/ })).toBeVisible();
  await expect(page.getByText(/you can look at it but not sign in/)).toBeVisible();
  await expect(page.getByRole("button", { name: /Sign in|^Mint$|^Send$/ })).toHaveCount(0);
  await page.getByRole("link", { name: /View All/ }).click();
  await expect(page).toHaveURL(`/txs?backend=${OTHER_BACKEND}`);
});
