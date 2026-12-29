<script>
  import { createEventDispatcher, onDestroy, onMount } from "svelte";
  import { parseAccount, paymentFromLink, transferError } from "./account.js";
  import { formatUnits, parseAmount } from "./amount.js";
  import { backend, config, ledgerAs } from "./canisters.js";
  import { currentIdentity, isSignedIn, onSessionChange, signIn, signOut } from "./session.js";

  export let symbol;
  export let decimals;
  export let fee;
  export let testMode;

  const changed = createEventDispatcher();
  let asked = paymentFromLink(window.location.search);

  let ledger = null;
  let principal = "";
  let balance = null;
  let busy = "";
  let notice = {};
  let mintTo = "";
  let mintAmount = "1000";
  let { to, subaccount, amount } = asked;

  const tokens = (units) => `${formatUnits(units, decimals)} ${symbol}`;

  async function enter(identity) {
    if (!identity) return;
    ledger = ledgerAs(identity);
    principal = identity.getPrincipal().toText();
    balance = await ledger.get_my_balance();
  }

  function forget() {
    ledger = balance = null;
    principal = "";
  }

  /** Run one action at a time and show how it ended next to its form. */
  async function run(form, action) {
    busy = form;
    notice = {};
    try {
      notice = { form, text: await action() };
    } catch (e) {
      console.error(`${form} failed:`, e);
      notice = { form, error: true, text: e.message || `The ${form} failed` };
      if (principal && !isSignedIn()) {
        forget();
        notice = { form: "sign-in", error: true, text: "Your sign-in has ended: sign in again" };
      }
    } finally {
      busy = "";
    }
  }

  function amountOf(text) {
    const units = parseAmount(text, decimals);
    if (!units) throw new Error(`Enter an amount above 0, with a point and at most ${decimals} decimals`);
    return units;
  }

  const isMe = (account) => account.owner.toText() === principal && !account.subaccount.length;

  const enterWithII = () => run("sign-in", async () => enter(await signIn()));

  const leave = () =>
    run("sign-out", async () => {
      try {
        await signOut();
      } finally {
        forget();
      }
    });

  const mint = () =>
    run("mint", async () => {
      if (!mintTo.trim() && !principal) throw new Error("Sign in, or enter who gets the tokens");
      const units = amountOf(mintAmount);
      const recipient = parseAccount(mintTo.trim() || principal);
      const result = await (ledger || backend).mint({ to: recipient, amount: units });
      if (!result.success) throw new Error(result.error[0] || "The ledger refused to mint");
      if (isMe(recipient)) balance = result.new_balance[0];
      changed("change");
      return `Minted ${tokens(units)}`;
    });

  const transfer = () =>
    run("transfer", async () => {
      const recipient = parseAccount(to, subaccount);
      const units = amountOf(amount);
      const spent = BigInt(fee) + (isMe(recipient) ? 0n : units);
      balance = await ledger.get_my_balance();
      const result = await ledger
        .icrc1_transfer({
          to: recipient,
          amount: units,
          fee: [BigInt(fee)],
          memo: [],
          from_subaccount: [],
          created_at_time: [],
        })
        .catch((e) => {
          console.error("The ledger's answer was lost:", e);
          throw new Error("No answer from the ledger. Reload and check your balance before you send it again");
        });
      if (result.Err) throw new Error(transferError(result.Err, tokens));
      balance = balance >= spent ? balance - spent : null;
      to = subaccount = amount = "";
      asked = {};
      window.history.replaceState(window.history.state, "", window.location.pathname);
      changed("change");
      return `Sent ${tokens(units)}, transaction #${result.Ok}`;
    });

  let stop = () => {};
  onMount(async () => {
    if (!config.canSignIn) return;
    stop = onSessionChange(() => principal && !busy && !isSignedIn() && forget());
    await run("sign-in", async () => enter(await currentIdentity()));
  });
  onDestroy(() => stop());
</script>

<div class="wallet">
  {#if testMode}
    <p class="test-money">🧪 <strong>Test money.</strong> {symbol} has no real value: anyone can create it here.</p>
  {/if}

  <div class="card" data-testid="account">
    <h2>👤 My account</h2>
    {#if !config.canSignIn}
      <p class="hint">This link shows another ledger than this site's own, so you can look at it but not sign in.</p>
    {:else if principal}
      <div class="account">
        <div>
          <div class="stat-label">Balance</div>
          <div class="stat-value" data-testid="balance">{balance === null ? "…" : tokens(balance)}</div>
        </div>
        <div class="who">
          <div class="stat-label">My principal</div>
          <code data-testid="principal">{principal}</code>
        </div>
        <button class="secondary-button" on:click={leave} disabled={Boolean(busy)}>Sign out</button>
      </div>
    {:else}
      <p class="hint">Sign in to see your balance{testMode ? ", mint tokens to yourself" : ""} and make transfers.</p>
      <button class="mint-button" on:click={enterWithII} disabled={Boolean(busy)}>Sign in with Internet Identity</button>
    {/if}
    {#if notice.form?.startsWith("sign") && notice.error}<div class="mint-error" role="alert">{notice.text}</div>{/if}
  </div>

  {#if testMode && config.canSignIn}
    <form class="card mint-form" on:submit|preventDefault={mint}>
      <h2>🪙 Mint</h2>
      <div class="form-row">
        <div class="form-group">
          <label for="mint-to">Recipient</label>
          <input id="mint-to" bind:value={mintTo} placeholder={principal ? "Me" : "Principal"} disabled={Boolean(busy)} />
        </div>
        <div class="form-group amount-group">
          <label for="mint-amount">Amount to mint</label>
          <input id="mint-amount" inputmode="decimal" bind:value={mintAmount} disabled={Boolean(busy)} />
        </div>
        <button class="mint-button" disabled={Boolean(busy)}>{busy === "mint" ? "Minting…" : "Mint"}</button>
      </div>
      {#if notice.form === "mint"}
        <div class={notice.error ? "mint-error" : "mint-success"} role={notice.error ? "alert" : "status"}>{notice.text}</div>
      {/if}
    </form>
  {/if}

  {#if config.canSignIn && (principal || asked.to)}
    <form class="card mint-form" on:submit|preventDefault={transfer}>
      <h2>📤 Transfer</h2>
      <div class="form-row">
        <div class="form-group">
          <label for="to">To (principal)</label>
          <input id="to" bind:value={to} disabled={Boolean(busy)} required />
        </div>
        <div class="form-group amount-group">
          <label for="amount">Amount to send</label>
          <input id="amount" inputmode="decimal" bind:value={amount} placeholder="0.00" disabled={Boolean(busy)} required />
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label for="subaccount">Subaccount (only to pay an invoice)</label>
          <input id="subaccount" bind:value={subaccount} placeholder="64 hexadecimal characters" disabled={Boolean(busy)} />
        </div>
        <button class="mint-button" disabled={Boolean(busy) || !principal}>
          {busy === "transfer" ? "Sending…" : "Send"}
        </button>
      </div>
      <p class="hint">{principal ? `The ledger's fee is ${tokens(fee)}, on top of the amount.` : "Sign in to send it."}</p>
      {#if notice.form === "transfer"}
        <div class={notice.error ? "mint-error" : "mint-success"} role={notice.error ? "alert" : "status"}>{notice.text}</div>
      {/if}
    </form>
  {/if}
</div>

<style>
  .wallet {
    display: grid;
    gap: 16px;
    margin-bottom: 24px;
  }

  .test-money {
    margin: 0;
    padding: 12px 16px;
    border: 1px solid #fde68a;
    border-radius: 8px;
    background: #fffbeb;
    color: #92400e;
  }

  .account {
    display: flex;
    flex-wrap: wrap;
    gap: 24px;
    align-items: center;
  }

  .who {
    flex: 1;
    min-width: 0;
  }

  .who code {
    overflow-wrap: anywhere;
  }

  .hint {
    margin: 8px 0;
    color: var(--color-text-secondary);
    font-size: 0.875rem;
  }

  .form-row + .form-row {
    margin-top: 12px;
  }

  .secondary-button {
    padding: 10px 20px;
    border: 1px solid var(--color-border);
    border-radius: 8px;
    background: var(--color-bg-primary);
    color: var(--color-text-primary);
    font-weight: 600;
    cursor: pointer;
  }

  @media (max-width: 640px) {
    .form-row {
      flex-direction: column;
      align-items: stretch;
    }

    .mint-form .form-group.amount-group {
      max-width: none;
    }
  }
</style>
