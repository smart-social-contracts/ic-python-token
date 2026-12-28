# Simple Token - ICRC-1

A simple ICRC-1 token implementation using Basilisk (Python CDK for the Internet Computer).

## Features

- **ICRC-1 Standard Compliant**: Implements core ICRC-1 token standard methods
- **Basilisk Backend**: Written in Python using Basilisk CDK
- **Frontend**: supply, holders and transactions; signed in with Internet Identity: balance, transfers, and minting in test mode
- **Persistent Storage**: Uses `ic-python-db` for balance storage

## Token Configuration

- **Name**: Simple Token
- **Symbol**: SMPL
- **Decimals**: 8
- **Initial Supply**: 1,000,000,000 SMPL
- **Transfer Fee**: 0.0001 SMPL

## ICRC-1 Methods

| Method | Type | Description |
|--------|------|-------------|
| `icrc1_name` | Query | Returns token name |
| `icrc1_symbol` | Query | Returns token symbol |
| `icrc1_decimals` | Query | Returns decimal places |
| `icrc1_fee` | Query | Returns transfer fee |
| `icrc1_total_supply` | Query | Returns total supply |
| `icrc1_balance_of` | Query | Returns account balance |
| `icrc1_transfer` | Update | Transfer tokens |
| `icrc1_metadata` | Query | Returns token metadata |

## Prerequisites

- [icp-cli](https://github.com/dfinity/icp-cli) (`npm install -g @icp-sdk/icp-cli`)
- Python 3.10+
- Node.js 18+

## Running Locally

```bash
# Start the local replica
icp network start -d

# Install Python dependencies
pip install -r requirements.txt

# Install frontend dependencies
cd src/token_frontend && npm install && cd ../..

# Deploy canisters
icp deploy
```

The frontend will be available at the URL shown after deployment.

## The page on a site

The page reads its ledger from `/canister_ids.js`, next to `index.html`:

```js
globalThis.__CANISTER_IDS = {"token_backend": "<ledger>", "derivation_origin": "https://gos.earth"};
```

- `derivation_origin` (optional) gives people the principal they have on that site, whose
  `/.well-known/ii-alternative-origins` must list the page's own address.
- `/?to=<principal>&subaccount=<hex>&amount=<tokens>` fills in a transfer, for example to pay an invoice.
- `/?backend=<ledger>` shows another ledger, without sign-in.

`scripts/run_page_tests.sh` tests the page in a browser and records it on video.

## Testing with icp

```bash
# Get token name
icp canister call token_backend icrc1_name '()'

# Get total supply
icp canister call token_backend icrc1_total_supply '()'

# Get your balance
icp canister call token_backend get_my_balance '()'

# Get all token info
icp canister call token_backend get_token_info '()'
```

## Project Structure

```
token/
├── icp.yaml                 # icp-cli configuration
├── requirements.txt         # Python dependencies
└── src/
    ├── token_backend/       # Basilisk backend
    │   ├── src/main.py      # ICRC-1 implementation
    │   └── token_backend.did # Candid interface
    └── token_frontend/      # SvelteKit frontend
        └── src/
            └── routes/+page.svelte
```

## Upgrading a ledger in place

Basilisk 0.11.21 moved stable storage to ic-stable-structures, with no way back to the layout of
basilisk 0.10. An upgrade keeps a ledger only between builds that share a layout:

| A ledger running | Layout | Upgrade to this build |
|---|---|---|
| ic-tokens v0.1.0 (module `a1734ad2…`, realms-gos v0.7.0's `token-backend`) | basilisk 0.11 | keeps everything |
| this build, or a later one on basilisk 0.11 | basilisk 0.11 | keeps everything |
| ic-python-token v0.5.2 (`2b9f2595…`) or v0.6.0 (`4944db4e…`) | basilisk 0.10 | refused: the ledger stays as it was |

The refusal is the `post_upgrade` check in `main.py`: it traps when it finds no ledger, so the IC
keeps the old module and its memory. Before this check, ic-python-token v0.6.0 installed over an
ic-tokens v0.1.0 ledger answered a supply of 0, no owner, every balance 0 and no transactions.

`tests/upgrade/test_upgrade.py` proves each row on PocketIC: it seeds every starting build,
upgrades it, and compares everything the ledger answers before and after.

```bash
cd token
CANISTER_CANDID_PATH=src/token_backend/token_backend.did python -m basilisk token_backend src/token_backend/src/main.py
POCKET_IC_BIN=<pocket-ic server> pytest tests/upgrade -v -s
```
