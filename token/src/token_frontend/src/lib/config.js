/**
 * Which ledger the page shows and how it signs people in.
 *
 * `ids` is what the site's /canister_ids.js sets (token_backend, internet_identity, derivation_origin); `built` is the
 * ledger the build named. ?backend= shows any other ledger, but read-only: with sign-in, a link could have a visitor
 * move the real tokens they hold on it.
 */
export function resolveConfig({ ids = {}, built = "", location }) {
  const own = ids.token_backend || built;
  const asked = new URLSearchParams(location.search).get("backend") || "";
  const local = location.hostname.endsWith("localhost") || location.hostname === "127.0.0.1";
  const agentOptions = local
    ? { host: location.origin, shouldFetchRootKey: true }
    : { host: "https://icp-api.io" };
  return {
    backend: asked || own,
    canSignIn: Boolean(own) && (!asked || asked === own),
    /** A page of this site, still showing the ledger the link asked for. */
    pageOf: (path) => (asked ? `${path}${path.includes("?") ? "&" : "?"}backend=${encodeURIComponent(asked)}` : path),
    agentOptions,
    authOptions: {
      agentOptions,
      ...(ids.derivation_origin ? { derivationOrigin: ids.derivation_origin } : {}),
      ...(local && ids.internet_identity
        ? {
            identityProvider: {
              authorizeUrl: new URL("/authorize", ids.internet_identity).href,
              canisterId: "rdmx6-jaaaa-aaaaa-aaadq-cai",
            },
          }
        : {}),
    },
  };
}
