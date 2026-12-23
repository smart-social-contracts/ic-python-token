#!/bin/bash
# Deploy the Token canisters on a local icp-cli network and make a few calls
# Usage: ./token/scripts/deploy_local.sh [--clean]

set -e

# Navigate to the token dir if we're at repo root
if [ -d "token/src" ]; then
    cd token
fi

if [ "$1" == "--clean" ]; then
    echo "Starting the local network with a clean state..."
    icp network stop 2>/dev/null || true
    icp network start -d
elif icp network ping >/dev/null 2>&1; then
    echo "The local network is already running"
else
    echo "Starting the local network..."
    icp network start -d
fi

pip install -q -r requirements.txt

echo "Deploying token_backend..."
icp deploy token_backend --mode reinstall --args '(record { name = "Simple Token"; symbol = "SMPL"; decimals = 8 : nat8; total_supply = 100_000_000_000_000_000 : nat; fee = 10_000 : nat; test = opt true })' --yes

# The frontend finds its backend through this id when it is built.
export CANISTER_ID_TOKEN_BACKEND="$(icp canister status token_backend --id-only)"
echo "Deploying token_frontend..."
icp deploy token_frontend --mode reinstall --yes

# Run basic tests
echo ""
echo "Running basic canister calls..."
echo "================================"

echo "Token Info:"
icp canister call token_backend get_token_info '()'

echo ""
echo "Token Name:"
icp canister call token_backend icrc1_name '()'

echo ""
echo "Token Symbol:"
icp canister call token_backend icrc1_symbol '()'

echo ""
echo "Total Supply:"
icp canister call token_backend icrc1_total_supply '()'

echo ""
echo "Owner:"
icp canister call token_backend get_owner '()'

echo ""
echo "✅ Local deployment successful!"
echo "Frontend URL: http://$(icp canister status token_frontend --id-only).localhost:8000/"
