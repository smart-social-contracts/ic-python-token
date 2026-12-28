import { DelegationChain } from "@icp-sdk/core/identity";
import { Principal } from "@icp-sdk/core/principal";

const INTERNET_IDENTITY = Principal.fromText("rdmx6-jaaaa-aaaaa-aaadq-cai");
const HOUR = 60 * 60 * 1000;

async function makeKeys() {
  const pair = () => crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"]);
  const keys = (window.__sessionKeys = { session: await pair(), app: await pair() });
  const der = async (key) => [...new Uint8Array(await crypto.subtle.exportKey("spki", key.publicKey))];
  return { session: await der(keys.session), app: await der(keys.app) };
}

function storeSession({ chains, state }) {
  const { session, app } = window.__sessionKeys;
  localStorage.setItem("ic-session-state", state);
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("auth-client-db", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("ic-keyval");
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const tx = open.result.transaction("ic-keyval", "readwrite");
      tx.objectStore("ic-keyval").put({ keyPair: session, chain: chains.session }, "session");
      tx.objectStore("ic-keyval").put({ keyPair: app, chain: chains.app }, "app");
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    };
  });
}

/**
 * TEST-ONLY SHORTCUT, as in realms-gos (tests/gaas/portal.ts): writes the session @icp-sdk/auth v11 keeps after an
 * Internet Identity sign-in, delegated by the user's own key. The page then runs its real path from that session.
 */
export async function signIn(page, user) {
  const until = new Date(Date.now() + HOUR);
  const chain = async (der, targets) => {
    const key = { toDer: () => Uint8Array.from(der) };
    return JSON.stringify((await DelegationChain.create(user, key, until, { targets })).toJSON());
  };
  await page.goto("/");
  const keys = await page.evaluate(makeKeys);
  await page.evaluate(storeSession, {
    chains: { session: await chain(keys.session, [INTERNET_IDENTITY]), app: await chain(keys.app) },
    state: `${user.getPrincipal().toText()}|${until.getTime()}000000`,
  });
  await page.reload();
}
