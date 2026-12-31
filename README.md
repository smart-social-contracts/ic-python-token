# ic-python-token

Token implementations for the Internet Computer using [Basilisk](https://github.com/smart-social-contracts/basilisk) (Python CDK).

Forked from [kybra-simple-token](https://github.com/smart-social-contracts/kybra-simple-token) and migrated to Basilisk.

## 🚀 Live Demos

| | Fungible Token (ICRC-1) | NFT (ICRC-7/37) |
|--|-------------------------|-----------------|
| **Try it now** | **[Token App](https://xglmt-7aaaa-aaaah-qq3yq-cai.icp0.io)** | **[NFT App](https://6aqo3-fqaaa-aaaaf-qdohq-cai.icp0.io)** |
| Backend API | [Candid UI](https://a4gq6-oaaaa-aaaab-qaa4q-cai.raw.icp0.io/?id=xbkkh-syaaa-aaaah-qq3ya-cai) | [Candid UI](https://a4gq6-oaaaa-aaaab-qaa4q-cai.raw.icp0.io/?id=6hrip-iiaaa-aaaaf-qdoha-cai) |

---

## Modules

| Module | Standards | Description |
|--------|-----------|-------------|
| [`token/`](./token/) | **ICRC-1** | Fungible token implementation |
| [`nft/`](./nft/) | **ICRC-7, ICRC-37** | NFT with approvals & transfer-from |

---

## ICRC-1 Fungible Token (`token/`)

An ICRC-1 token implementation using `basilisk`, `ic_python_db`, and `ic_python_logging`.

### Canister IDs (Staging)

| Canister | ID | Dashboard |
|----------|----|----|
| Backend | `xbkkh-syaaa-aaaah-qq3ya-cai` | [View](https://dashboard.internetcomputer.org/canister/xbkkh-syaaa-aaaah-qq3ya-cai) |
| Frontend | `xglmt-7aaaa-aaaah-qq3yq-cai` | [View](https://dashboard.internetcomputer.org/canister/xglmt-7aaaa-aaaah-qq3yq-cai) |

### Features

- **ICRC-1 Compliant** - Full ICRC-1 token standard implementation
- **Basilisk Python Backend** - Built with Basilisk CDK for the Internet Computer
- **SvelteKit Frontend** - Modern web interface with:
  - Token information display
  - Token distribution pie chart visualization
  - Sign-in with Internet Identity: balance, transfers, and minting when test mode is enabled
  - Payment links that fill in a transfer
- **Test Mode** - Optional public minting for testing purposes
- **Transaction Indexer** - Built-in transaction history tracking

## Prerequisites

- Python 3.10 or 3.11
- icp-cli (`npm install -g @icp-sdk/icp-cli`)
- Node.js

## Setup

```bash
cd token

# Create and activate virtual environment
python3.10 -m venv ../venv
source ../venv/bin/activate

# Install dependencies
pip install -r requirements.txt
npm install
```

## Deploy Token

```bash
# Start local replica
icp network start -d

# Deploy all canisters
icp deploy
```

The token is initialized with **1 billion SMPL tokens** (with 8 decimals) assigned to the deployer.

## Query Token Info

```bash
# Get token metadata
icp canister call token_backend get_token_info '()'

# Get token name
icp canister call token_backend icrc1_name '()'

# Get token symbol
icp canister call token_backend icrc1_symbol '()'

# Get total supply
icp canister call token_backend icrc1_total_supply '()'

# Get your balance
icp canister call token_backend get_my_balance '()'

# Get your principal
icp canister call token_backend get_my_principal '()'
```

## Transfer Tokens

Transfer tokens to another principal:

```bash
# Transfer 1000 tokens (with 8 decimals = 100000000000 units)
icp canister call token_backend icrc1_transfer '(record {
  to = record {
    owner = principal "aaaaa-aa";
    subaccount = null
  };
  amount = 100000000000 : nat;
  fee = null;
  memo = null;
  from_subaccount = null;
  created_at_time = null
})'
```

### Transfer Examples

```bash
# Transfer 10 SMPL tokens to a specific principal
icp canister call token_backend icrc1_transfer '(record {
  to = record {
    owner = principal "rrkah-fqaaa-aaaaa-aaaaq-cai";
    subaccount = null
  };
  amount = 1000000000 : nat;
  fee = null;
  memo = null;
  from_subaccount = null;
  created_at_time = null
})'

# Check balance of an account
icp canister call token_backend icrc1_balance_of '(record {
  owner = principal "rrkah-fqaaa-aaaaa-aaaaq-cai";
  subaccount = null
})'
```

### Transfer Result

`icrc1_transfer` returns the standard ICRC-1 `variant { Ok : nat; Err : TransferError }`:
`Ok` holds the block index of the transfer, and `Err` is `BadFee` (a `fee` other than
`icrc1_fee` was given) or `InsufficientFunds` (the sender cannot cover amount plus fee).
A transfer with `created_at_time` is done once: a repeat is answered `Duplicate` with the
first one's block. A time over 24 hours ago is `TooOld`, one ahead of the ledger's clock
`CreatedInFuture`.

> **Breaking change in 0.6.0:** before this version `icrc1_transfer` returned
> `record { success; block_index; error }`. Callers must read `Ok` / `Err` instead.

## Mint Tokens

Minting is controlled by the `test` flag during initialization:
- **Test Mode (`test = opt true`)**: Anyone can mint tokens (for testing)
- **Production Mode (`test = opt false` or not set)**: Only the owner can mint

```bash
# Check if test mode is enabled
icp canister call token_backend is_test_mode '()'

# Get the token owner
icp canister call token_backend get_owner '()'

# Mint 1000 tokens to a principal
icp canister call token_backend mint '(record {
  to = record {
    owner = principal "aaaaa-aa";
    subaccount = null
  };
  amount = 100000000000 : nat
})'
```

### Mint Examples

```bash
# Mint 500 SMPL to yourself
icp canister call token_backend mint '(record {
  to = record {
    owner = principal "'$(icp identity principal)'";
    subaccount = null
  };
  amount = 50000000000 : nat
})'

# Verify the new total supply
icp canister call token_backend icrc1_total_supply '()'
```

## Token Distribution

Query the token distribution across all holders:

```bash
# Get all holders and their balances
icp canister call token_backend get_token_distribution '()'
```

## Token Configuration

| Property | Value |
|----------|-------|
| Name | Simple Token |
| Symbol | SMPL |
| Decimals | 8 |
| Fee | 10,000 (0.0001 SMPL) |
| Initial Supply | 1,000,000,000 SMPL |

## Run Tests

```bash
python3 tests/backend/test_token.py
```

## Project Structure

```
ic-python-token/
├── .github/workflows/       # CI/CD workflows
├── token/                   # ICRC-1 Fungible Token
│   ├── src/
│   │   ├── token_backend/   # Basilisk Python backend
│   │   └── token_frontend/  # SvelteKit frontend
│   ├── tests/
│   └── icp.yaml
├── nft/                     # ICRC-7/ICRC-37 NFT
│   ├── src/
│   │   └── nft_backend/     # Basilisk Python backend
│   ├── tests/
│   └── icp.yaml
└── README.md
```

---

## ICRC-7/ICRC-37 NFT (`nft/`)

A non-fungible token implementation with approval and transfer-from support.

### Canister IDs (Staging)

| Canister | ID | Dashboard |
|----------|----|----|
| Backend | `6hrip-iiaaa-aaaaf-qdoha-cai` | [View](https://dashboard.internetcomputer.org/canister/6hrip-iiaaa-aaaaf-qdoha-cai) |
| Frontend | `6aqo3-fqaaa-aaaaf-qdohq-cai` | [View](https://dashboard.internetcomputer.org/canister/6aqo3-fqaaa-aaaaf-qdohq-cai) |

### Features

- **ICRC-7** - NFT standard (ownership, metadata, transfers)
- **ICRC-37** - Approval & transfer-from (delegated transfers, marketplace support)
- Transaction history logging
- Supply cap enforcement

### Quick Start

```bash
cd nft
pip install -r requirements.txt
icp network start -d
icp deploy
```

### Usage

```bash
# Mint an NFT (test mode)
icp canister call nft_backend mint '(record {
    token_id = 1 : nat;
    owner = record { owner = principal "'$(icp identity principal)'"; subaccount = null };
    metadata = opt vec { record { "name"; variant { Text = "My NFT" } } }
})'

# Check owner
icp canister call nft_backend icrc7_owner_of '(1 : nat)'

# Transfer NFT
icp canister call nft_backend icrc7_transfer '(vec { record {
    from_subaccount = null;
    to = record { owner = principal "xxxxx-xxxxx"; subaccount = null };
    token_id = 1 : nat;
    memo = null;
    created_at_time = null
}})'
```

See [`nft/README.md`](./nft/README.md) for full API documentation.

---

## License

MIT
