import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const ME = "rrkah-fqaaa-aaaaa-aaaaq-cai";
const REALM = "ryjl3-tyaaa-aaaaa-aaaba-cai";
const INVOICE = "00".repeat(31) + "2a";
const me = { getPrincipal: () => ({ toText: () => ME }) };

const mocks = vi.hoisted(() => ({
  config: { canSignIn: true },
  backend: { mint: vi.fn() },
  ledger: { get_my_balance: vi.fn(), mint: vi.fn(), icrc1_transfer: vi.fn() },
  session: { currentIdentity: vi.fn(), isSignedIn: vi.fn(), onSessionChange: vi.fn(), signIn: vi.fn(), signOut: vi.fn() },
}));
vi.mock("../../src/lib/canisters.js", () => ({
  config: mocks.config,
  backend: mocks.backend,
  ledgerAs: () => mocks.ledger,
}));
vi.mock("../../src/lib/session.js", () => mocks.session);
const { default: Wallet } = await import("../../src/lib/Wallet.svelte");

const changed = vi.fn();
function open({ testMode = true, search = "" } = {}) {
  window.history.replaceState({}, "", `/${search}`);
  const { component } = render(Wallet, { symbol: "TEST", decimals: 8, fee: 10_000, testMode });
  component.$on("change", changed);
}
const type = (label, value) => fireEvent.input(screen.getByLabelText(label), { target: { value } });
const signedIn = () => waitFor(() => expect(screen.getByRole("button", { name: "Sign out" }).disabled).toBe(false));
const click = (name) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  vi.resetAllMocks();
  mocks.config.canSignIn = true;
  mocks.session.currentIdentity.mockResolvedValue(me);
  mocks.session.isSignedIn.mockReturnValue(true);
  mocks.session.onSessionChange.mockReturnValue(() => {});
  mocks.ledger.get_my_balance.mockResolvedValue(0n);
  vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(cleanup);

it("signs in, shows the balance, and signs out", async () => {
  mocks.session.currentIdentity.mockResolvedValue(null);
  mocks.session.signIn.mockResolvedValue(me);
  mocks.ledger.get_my_balance.mockResolvedValue(1_250_000_000n);
  open();
  await waitFor(() => expect(screen.getByRole("button", { name: /Sign in/ }).disabled).toBe(false));
  expect(screen.queryByText("📤 Transfer")).toBeNull();
  await click(/Sign in/);
  expect((await screen.findByTestId("balance")).textContent).toBe("12.5 TEST");
  expect(screen.getByTestId("principal").textContent).toBe(ME);
  await signedIn();
  await click("Sign out");
  expect(await screen.findByRole("button", { name: /Sign in/ })).toBeTruthy();
  expect(mocks.session.signOut).toHaveBeenCalledOnce();
});

it("says why a sign-in failed", async () => {
  mocks.session.currentIdentity.mockResolvedValue(null);
  mocks.session.signIn.mockRejectedValue(new Error("The window was closed"));
  open();
  await waitFor(() => expect(screen.getByRole("button", { name: /Sign in/ }).disabled).toBe(false));
  await click(/Sign in/);
  expect((await screen.findByRole("alert")).textContent).toBe("The window was closed");
});

it("mints to the signed-in person", async () => {
  mocks.ledger.mint.mockResolvedValue({ success: true, error: [], new_balance: [100_000_000_000n] });
  open();
  await signedIn();
  mocks.ledger.get_my_balance.mockRejectedValue(new Error("Failed to fetch"));
  await click("Mint");
  expect((await screen.findByRole("status")).textContent).toBe("Minted 1,000 TEST");
  const [{ to, amount }] = mocks.ledger.mint.mock.calls[0];
  expect([to.owner.toText(), to.subaccount, amount]).toEqual([ME, [], 100_000_000_000n]);
  expect(screen.getByTestId("balance").textContent).toBe("1,000 TEST");
  expect(changed).toHaveBeenCalledOnce();
});

it("mints to somebody else without a sign-in, but never to nobody", async () => {
  mocks.session.currentIdentity.mockResolvedValue(null);
  mocks.backend.mint.mockResolvedValueOnce({ success: true, error: [] });
  open();
  await waitFor(() => expect(screen.getByRole("button", { name: "Mint" }).disabled).toBe(false));
  await click("Mint");
  expect((await screen.findByRole("alert")).textContent).toContain("Sign in, or enter who");
  expect(mocks.backend.mint).not.toHaveBeenCalled();
  await type("Recipient", REALM);
  await click("Mint");
  await screen.findByRole("status");
  expect(mocks.backend.mint.mock.calls[0][0].to.owner.toText()).toBe(REALM);
  mocks.backend.mint.mockResolvedValueOnce({ success: false, error: ["Only the token owner can mint tokens"] });
  await click("Mint");
  expect((await screen.findByRole("alert")).textContent).toContain("Only the token owner");
  mocks.backend.mint.mockResolvedValueOnce({ success: false, error: [] });
  await click("Mint");
  await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("refused to mint"));
});

it("pays the invoice a link names, once the person sends it", async () => {
  mocks.ledger.icrc1_transfer.mockResolvedValue({ Ok: 7n });
  mocks.ledger.get_my_balance.mockResolvedValue(100_000_000_000n);
  open({ search: `?to=${REALM}&subaccount=${INVOICE}&amount=50` });
  await signedIn();
  expect(mocks.ledger.icrc1_transfer).not.toHaveBeenCalled();
  await click("Send");
  expect((await screen.findByRole("status")).textContent).toBe("Sent 50 TEST, transaction #7");
  const [sent] = mocks.ledger.icrc1_transfer.mock.calls[0];
  expect([sent.to.owner.toText(), sent.to.subaccount[0][31], sent.amount, sent.fee]).toEqual([
    REALM,
    42,
    5_000_000_000n,
    [10_000n],
  ]);
  expect(screen.getByLabelText("To (principal)").value).toBe("");
  expect(screen.getByTestId("balance").textContent).toBe("949.9999 TEST");
  expect(window.location.search).toBe("");
});

it("counts what arrived since the page opened, and sends nothing when the balance cannot be read", async () => {
  mocks.ledger.icrc1_transfer.mockResolvedValue({ Ok: 8n });
  mocks.ledger.get_my_balance.mockRejectedValueOnce(new Error("Failed to fetch"));
  open({ search: `?to=${REALM}&amount=50` });
  await signedIn();
  expect(screen.getByTestId("balance").textContent).toBe("…");
  mocks.ledger.get_my_balance.mockRejectedValueOnce(new Error("Failed to fetch"));
  await click("Send");
  await screen.findByRole("alert");
  expect(mocks.ledger.icrc1_transfer).not.toHaveBeenCalled();
  mocks.ledger.get_my_balance.mockResolvedValueOnce(100_000_000_000n);
  await click("Send");
  await screen.findByRole("status");
  expect(screen.getByTestId("balance").textContent).toBe("949.9999 TEST");
  mocks.ledger.get_my_balance.mockResolvedValueOnce(0n);
  await type("To (principal)", REALM);
  await type("Amount to send", "50");
  await click("Send");
  await waitFor(() => expect(mocks.ledger.icrc1_transfer).toHaveBeenCalledTimes(2));
  expect((await screen.findByRole("status")).textContent).toContain("Sent 50 TEST");
  expect(screen.getByTestId("balance").textContent).toBe("…");
});

it("keeps the form and says what is wrong when a transfer fails", async () => {
  mocks.ledger.icrc1_transfer.mockResolvedValueOnce({ Err: { InsufficientFunds: { balance: 100_000_000n } } });
  open();
  await signedIn();
  await type("To (principal)", REALM);
  await type("Amount to send", "1,5");
  await click("Send");
  expect((await screen.findByRole("alert")).textContent).toContain("with a point");
  await type("Amount to send", "5");
  await click("Send");
  await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("you have 1 TEST"));
  expect(screen.getByLabelText("To (principal)").value).toBe(REALM);
  mocks.ledger.icrc1_transfer.mockRejectedValueOnce(new Error("Failed to fetch"));
  await click("Send");
  await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("check your balance before you send"));
});

it("takes only the fee when somebody pays themselves", async () => {
  mocks.ledger.icrc1_transfer.mockResolvedValue({ Ok: 1n });
  mocks.ledger.get_my_balance.mockResolvedValue(100_000_000n);
  open();
  await signedIn();
  await type("To (principal)", ME);
  await type("Amount to send", "0.5");
  await click("Send");
  await screen.findByRole("status");
  expect(screen.getByTestId("balance").textContent).toBe("0.9999 TEST");
});

it("signs out here even when Internet Identity cannot be told", async () => {
  mocks.session.signOut.mockRejectedValue({});
  open();
  await signedIn();
  await click("Sign out");
  expect((await screen.findByRole("alert")).textContent).toBe("The sign-out failed");
  expect(screen.queryByTestId("principal")).toBeNull();
  expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
});

it("asks to sign in again once the sign-in has ended", async () => {
  open();
  await signedIn();
  mocks.session.isSignedIn.mockReturnValue(false);
  mocks.ledger.mint.mockRejectedValue(new Error("The session has expired"));
  await click("Mint");
  expect((await screen.findByRole("alert")).textContent).toContain("sign in again");
  expect(screen.queryByTestId("principal")).toBeNull();
});

it("follows a sign-out in another tab", async () => {
  open();
  await signedIn();
  const [[listener]] = mocks.session.onSessionChange.mock.calls;
  listener();
  expect(screen.getByTestId("principal")).toBeTruthy();
  mocks.session.isSignedIn.mockReturnValue(false);
  listener();
  await waitFor(() => expect(screen.queryByTestId("principal")).toBeNull());
});

it("shows a payment link to a signed-out visitor, who cannot send it yet", async () => {
  mocks.session.currentIdentity.mockResolvedValue(null);
  open({ search: `?to=${REALM}&amount=50` });
  expect(await screen.findByText("Sign in to send it.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Send" }).disabled).toBe(true);
});

it("offers neither minting nor the test money notice on a real ledger", async () => {
  open({ testMode: false });
  await signedIn();
  expect(screen.queryByRole("button", { name: "Mint" })).toBeNull();
  expect(screen.queryByText("Test money.")).toBeNull();
});

it("only shows a ledger that is not the site's own", async () => {
  mocks.config.canSignIn = false;
  open({ search: `?to=${REALM}&amount=50` });
  expect(screen.getByText(/not sign in/)).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
  expect(mocks.session.currentIdentity).not.toHaveBeenCalled();
});
