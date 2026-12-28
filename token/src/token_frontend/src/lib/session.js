import { AuthClient } from "@icp-sdk/auth/client";
import { config } from "./canisters.js";

const SESSION_NS = BigInt(7 * 24 * 60 * 60) * 1_000_000_000n;
let client;
const authClient = () => (client ??= new AuthClient(config.authOptions));

/** Who is signed in here, or null: a stored sign-in that can no longer act counts as none. */
export async function currentIdentity() {
  try {
    const identity = await authClient().getIdentity();
    return identity.getPrincipal().isAnonymous() ? null : identity;
  } catch (e) {
    console.warn("The stored sign-in is not usable:", e);
    return null;
  }
}

/** Opens Internet Identity: call it in the click's own tick, or the browser blocks the window. */
export async function signIn() {
  await authClient().signIn({ maxTimeToLive: SESSION_NS });
  return currentIdentity();
}

export const signOut = () => authClient().signOut();

/** Whether this browser still records a sign-in: another tab may have ended it, or it expired. */
export const isSignedIn = () => authClient().isAuthenticated();

/** Calls `listener` when that may have changed; returns how to stop. */
export const onSessionChange = (listener) => authClient().subscribe(listener);
