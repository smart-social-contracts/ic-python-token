import { describe, expect, it } from "vitest";
import { resolveConfig } from "../../src/lib/config.js";

const at = (url) => new URL(url);
const OWN = "aaaaa-own";

describe("resolveConfig", () => {
  it("takes the site's ledger before the one the build named", () => {
    const location = at("https://test-money.example/");
    expect(resolveConfig({ ids: { token_backend: OWN }, built: "built", location }).backend).toBe(OWN);
    expect(resolveConfig({ built: "built", location })).toMatchObject({ backend: "built", canSignIn: true });
  });

  it("shows another ledger from the link, but never signs in to it", () => {
    const ids = { token_backend: OWN };
    const other = resolveConfig({ ids, location: at("https://test-money.example/?backend=other") });
    expect(other).toMatchObject({ backend: "other", canSignIn: false });
    expect(resolveConfig({ ids, location: at(`https://test-money.example/?backend=${OWN}`) }).canSignIn).toBe(true);
    expect(resolveConfig({ location: at("https://test-money.example/?backend=other") }).canSignIn).toBe(false);
  });

  it("keeps the ledger a link asked for from page to page", () => {
    const pageOf = (url) => resolveConfig({ location: at(url) }).pageOf;
    expect(pageOf("https://test-money.example/")("/txs")).toBe("/txs");
    const other = pageOf("https://test-money.example/?backend=other");
    expect([other("/txs"), other("/txs?page=2")]).toEqual(["/txs?backend=other", "/txs?page=2&backend=other"]);
  });

  it("has no ledger when nobody names one", () =>
    expect(resolveConfig({ location: at("https://test-money.example/") })).toMatchObject({
      backend: "",
      canSignIn: false,
    }));

  it("trusts only a local network's own root key", () => {
    const mainnet = resolveConfig({ location: at("https://test-money.example/") });
    expect(mainnet.agentOptions).toEqual({ host: "https://icp-api.io" });
    expect(mainnet.authOptions).toEqual({ agentOptions: mainnet.agentOptions });
    for (const url of ["http://page.localhost:8000/", "http://127.0.0.1:8000/"])
      expect(resolveConfig({ location: at(url) }).agentOptions).toEqual({
        host: at(url).origin,
        shouldFetchRootKey: true,
      });
  });

  it("signs in with the principals of the origin the site names", () => {
    const ids = { derivation_origin: "https://gos.earth", internet_identity: "https://id.ai" };
    expect(resolveConfig({ ids, location: at("https://test-money.example/") }).authOptions).toMatchObject({
      derivationOrigin: "https://gos.earth",
    });
  });

  it("signs in at a local Internet Identity on a local network", () => {
    const ids = { internet_identity: "http://id.ai.localhost:8000" };
    const { identityProvider, agentOptions } = resolveConfig({
      ids,
      location: at("http://page.localhost:8000/"),
    }).authOptions;
    expect(identityProvider.authorizeUrl).toBe("http://id.ai.localhost:8000/authorize");
    expect(agentOptions.shouldFetchRootKey).toBe(true);
  });
});
