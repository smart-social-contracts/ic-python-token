<script>
  import "../index.scss";
  import { backend, config, tokenInfo } from "$lib/canisters";
  import Wallet from "$lib/Wallet.svelte";
  import { onMount, onDestroy } from "svelte";
  import { Chart, PieController, ArcElement, Tooltip, Legend } from "chart.js";

  Chart.register(PieController, ArcElement, Tooltip, Legend);

  let tokenName = "Loading...";
  let tokenSymbol = "";
  let totalSupply = "Loading...";
  let decimals = 8;
  let fee = 0;
  let loading = true;
  let error = null;

  let testMode = false;

  let distributionLoading = true;
  let distributionError = null;
  let holderCount = 0;
  let topHolders = [];
  let chartCanvas;
  let chart = null;
  let chartData = [];

  let recentTxs = [];
  let txLoading = true;
  let totalTxCount = 0;
  let copiedAddr = null;

  async function copyToClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      copiedAddr = text;
      setTimeout(() => copiedAddr = null, 1500);
    } catch (e) {
      console.error("Copy failed:", e);
    }
  }

  const CHART_COLORS = [
    "#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6",
    "#06b6d4", "#ec4899", "#84cc16", "#6366f1", "#a3a3a3",
  ];

  function formatSupply(supply, dec) {
    const value = Number(supply) / Math.pow(10, dec);
    return value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function formatAmount(amount, dec) {
    const value = Number(amount) / Math.pow(10, dec);
    return value.toLocaleString(undefined, { maximumFractionDigits: 4 });
  }

  function truncateAddress(address) {
    if (!address) return "—";
    if (address.length <= 16) return address;
    return `${address.slice(0, 8)}...${address.slice(-6)}`;
  }

  function formatTimestamp(nanos) {
    const ms = Number(nanos) / 1_000_000;
    const date = new Date(ms);
    const now = new Date();
    const diff = now - date;
    
    if (diff < 60000) return "just now";
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    return date.toLocaleDateString();
  }

  async function refreshTokenInfo() {
    const info = await tokenInfo();
    totalSupply = formatSupply(info.total_supply, decimals);
  }

  async function loadDistribution() {
    distributionLoading = true;
    distributionError = null;

    try {
      const [distribution, holders] = await Promise.all([
        backend.get_token_distribution(),
        backend.get_top_holders(BigInt(10)),
      ]);
      
      holderCount = Number(distribution.holder_count);
      topHolders = holders;
      const total = Number(distribution.total_supply);

      if (distribution.holders.length === 0) {
        distributionLoading = false;
        return;
      }

      const TOP_N = 6;
      const allHolders = distribution.holders;
      chartData = [];
      let othersBalance = 0n;

      for (let i = 0; i < allHolders.length; i++) {
        if (i < TOP_N) {
          chartData.push({
            address: allHolders[i].address,
            balance: Number(allHolders[i].balance),
            percentage: (Number(allHolders[i].balance) / total) * 100,
          });
        } else {
          othersBalance += BigInt(allHolders[i].balance);
        }
      }

      if (othersBalance > 0n) {
        chartData.push({
          address: `Others (${allHolders.length - TOP_N})`,
          balance: Number(othersBalance),
          percentage: (Number(othersBalance) / total) * 100,
        });
      }

      if (chart) {
        chart.destroy();
        chart = null;
      }

      // Use requestAnimationFrame to ensure canvas is ready
      requestAnimationFrame(() => {
        if (chartCanvas && chartData.length > 0) {
          const ctx = chartCanvas.getContext('2d');
          chart = new Chart(ctx, {
            type: "pie",
            data: {
              labels: chartData.map((d) => truncateAddress(d.address)),
              datasets: [
                {
                  data: chartData.map((d) => d.balance),
                  backgroundColor: CHART_COLORS.slice(0, chartData.length),
                  borderColor: "#FFFFFF",
                  borderWidth: 2,
                },
              ],
            },
            options: {
              responsive: true,
              maintainAspectRatio: true,
              plugins: {
                legend: {
                  display: false,
                },
                tooltip: {
                  callbacks: {
                    label: (context) => {
                      const item = chartData[context.dataIndex];
                      const formattedBalance = formatSupply(item.balance, decimals);
                      return `${formattedBalance} ${tokenSymbol} (${item.percentage.toFixed(1)}%)`;
                    },
                    title: (context) => {
                      return chartData[context[0].dataIndex].address;
                    },
                  },
                },
              },
            },
          });
        }
      });

      distributionLoading = false;
    } catch (e) {
      console.error("Error loading distribution:", e);
      distributionError = e.message || "Failed to load distribution";
      distributionLoading = false;
    }
  }

  async function loadRecentTransactions() {
    txLoading = true;
    try {
      const result = await backend.get_transactions(BigInt(0), BigInt(5));
      recentTxs = result.transactions;
      totalTxCount = Number(result.total_count);
    } catch (e) {
      console.error("Error loading transactions:", e);
    } finally {
      txLoading = false;
    }
  }

  async function refresh() {
    await Promise.all([refreshTokenInfo(), loadDistribution(), loadRecentTransactions()]);
  }

  onMount(async () => {
    try {
      const [info, isTestMode] = await Promise.all([
        tokenInfo(),
        backend.is_test_mode(),
      ]);
      tokenName = info.name;
      tokenSymbol = info.symbol;
      decimals = Number(info.decimals);
      fee = Number(info.fee);
      totalSupply = formatSupply(info.total_supply, decimals);
      testMode = isTestMode;
      loading = false;

      await Promise.all([
        loadDistribution(),
        loadRecentTransactions(),
      ]);
    } catch (e) {
      console.error("Error fetching token info:", e);
      error = e.message || "Failed to load token info";
      loading = false;
    }
  });

  onDestroy(() => {
    if (chart) {
      chart.destroy();
    }
  });
</script>

<svelte:head><title>{tokenName}</title></svelte:head>

<main>
  <div class="dashboard">
    <header class="dashboard-header">
      <h1>🪙 {tokenName || "Token"} Dashboard</h1>
      {#if tokenSymbol}
        <span class="badge">{tokenSymbol}</span>
      {/if}
    </header>

    {#if loading}
      <div class="loading-container">
        <div class="loading">Loading dashboard...</div>
      </div>
    {:else if error}
      <div class="error">{error}</div>
    {:else}
      <Wallet symbol={tokenSymbol} {decimals} {fee} {testMode} on:change={refresh} />

      <!-- Stats Cards -->
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">Total Supply</div>
          <div class="stat-value supply">{totalSupply}</div>
          <div class="stat-unit">{tokenSymbol}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Holders</div>
          <div class="stat-value">{holderCount}</div>
          <div class="stat-unit">addresses</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Transactions</div>
          <div class="stat-value">{totalTxCount}</div>
          <div class="stat-unit">total</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Transfer Fee</div>
          <div class="stat-value">{formatAmount(fee, decimals)}</div>
          <div class="stat-unit">{tokenSymbol}</div>
        </div>
      </div>

      <div class="main-grid">
        <!-- Distribution Section -->
        <div class="card distribution-card">
          <h2>📊 Distribution</h2>
          {#if distributionLoading}
            <div class="loading">Loading...</div>
          {:else if distributionError}
            <div class="error">{distributionError}</div>
          {:else if holderCount === 0}
            <div class="no-data">No token holders yet</div>
          {:else}
            <div class="chart-wrapper">
              <canvas bind:this={chartCanvas}></canvas>
            </div>
            <div class="chart-legend">
              {#each chartData as item, i}
                <div class="legend-item">
                  <span class="legend-color" style="background: {CHART_COLORS[i]}"></span>
                  <span class="legend-label" title={item.address}>{truncateAddress(item.address)}</span>
                  <span class="legend-value">{item.percentage.toFixed(1)}%</span>
                </div>
              {/each}
            </div>
          {/if}
        </div>

        <!-- Top Holders Section -->
        <div class="card holders-card">
          <h2>🏆 Top Holders</h2>
          {#if distributionLoading}
            <div class="loading">Loading...</div>
          {:else if topHolders.length === 0}
            <div class="no-data">No holders yet</div>
          {:else}
            <table class="holders-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Address</th>
                  <th>Balance</th>
                </tr>
              </thead>
              <tbody>
                {#each topHolders.slice(0, 10) as holder, i}
                  <tr>
                    <td class="rank">{i + 1}</td>
                    <td class="address" title={holder.address}>
                      {truncateAddress(holder.address)}
                      <button class="copy-btn" on:click|stopPropagation={() => copyToClipboard(holder.address)}>
                        {copiedAddr === holder.address ? '✓' : '📋'}
                      </button>
                    </td>
                    <td class="balance">{formatAmount(holder.balance, decimals)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          {/if}
        </div>
      </div>

      <!-- Recent Transactions -->
      <div class="card transactions-card">
        <div class="card-header">
          <h2>📋 Recent Transactions</h2>
          <a href={config.pageOf("/txs")} class="view-all">View All →</a>
        </div>
        {#if txLoading}
          <div class="loading">Loading...</div>
        {:else if recentTxs.length === 0}
          <div class="no-data">No transactions yet</div>
        {:else}
          <table class="tx-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Type</th>
                <th>From</th>
                <th>To</th>
                <th>Amount</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {#each recentTxs as tx}
                <tr class="clickable" on:click={() => window.location.href = config.pageOf(`/tx/${tx.id}`)}>
                  <td class="tx-id">#{tx.id.toString()}</td>
                  <td><span class="tx-badge {tx.kind}">{tx.kind}</span></td>
                  <td class="address" title={tx.from_address}>{truncateAddress(tx.from_address)}</td>
                  <td class="address" title={tx.to_address}>{truncateAddress(tx.to_address)}</td>
                  <td class="amount">{formatAmount(tx.amount, decimals)}</td>
                  <td class="time">{formatTimestamp(tx.timestamp)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        {/if}
      </div>
    {/if}
  </div>
</main>
