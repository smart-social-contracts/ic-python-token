import { beforeEach, expect, it, vi } from "vitest";

const client = { getIdentity: vi.fn(), signIn: vi.fn(), signOut: vi.fn(), isAuthenticated: vi.fn(), subscribe: vi.fn() };
const created = vi.fn();
vi.mock("@icp-sdk/auth/client", () => ({
  AuthClient: class {
    constructor(options) {
      created(options);
      return client;
    }
  },
}));
vi.mock("../../src/lib/canisters.js", () => ({ config: { authOptions: { derivationOrigin: "https://gos.earth" } } }));
const { currentIdentity, isSignedIn, onSessionChange, signIn, signOut } = await import("../../src/lib/session.js");

const identity = (anonymous) => ({ getPrincipal: () => ({ isAnonymous: () => anonymous }) });
beforeEach(() => vi.clearAllMocks());

it("signs in for a week with the site's options, on one client", async () => {
  const me = identity(false);
  client.getIdentity.mockResolvedValue(me);
  expect(await signIn()).toBe(me);
  await signOut();
  expect(client.signIn).toHaveBeenCalledWith({ maxTimeToLive: 604_800_000_000_000n });
  expect(client.signOut).toHaveBeenCalledOnce();
  expect(created.mock.calls).toEqual([[{ derivationOrigin: "https://gos.earth" }]]);
});

it("tells whether the sign-in lasts, and when that changes", () => {
  const [listener, stop] = [vi.fn(), vi.fn()];
  client.isAuthenticated.mockReturnValue(false);
  client.subscribe.mockReturnValue(stop);
  expect(isSignedIn()).toBe(false);
  expect(onSessionChange(listener)).toBe(stop);
  expect(client.subscribe).toHaveBeenCalledWith(listener);
});

it("counts an anonymous or unusable sign-in as none", async () => {
  client.getIdentity.mockResolvedValueOnce(identity(true));
  expect(await currentIdentity()).toBeNull();
  vi.spyOn(console, "warn").mockImplementation(() => {});
  client.getIdentity.mockRejectedValueOnce(new Error("expired"));
  expect(await currentIdentity()).toBeNull();
});
