#!/bin/bash
# Deploy the NFT canisters on a local icp-cli network and make a few calls
# Usage: ./nft/scripts/deploy_local.sh [--clean]

set -e

# Navigate to the nft dir if we're at repo root
if [ -d "nft/src" ]; then
    cd nft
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

echo "Deploying nft_backend..."
icp deploy nft_backend --mode reinstall --args '(record { name = "Simple NFT"; symbol = "SNFT"; description = opt "A simple ICRC-7/ICRC-37 NFT collection"; supply_cap = null; test = opt true })' --yes

# The frontend finds its backend through this id when it is built.
export CANISTER_ID_NFT_BACKEND="$(icp canister status nft_backend --id-only)"
echo "Deploying nft_frontend..."
icp deploy nft_frontend --mode reinstall --yes

# Run basic tests
echo ""
echo "Running basic canister calls..."
echo "================================"

echo "Collection Name:"
icp canister call nft_backend icrc7_name '()'

echo ""
echo "Collection Symbol:"
icp canister call nft_backend icrc7_symbol '()'

echo ""
echo "Total Supply:"
icp canister call nft_backend icrc7_total_supply '()'

echo ""
echo "Test Mode:"
icp canister call nft_backend is_test_mode '()'

echo ""
echo "✅ Local deployment successful!"
echo "Frontend URL: http://$(icp canister status nft_frontend --id-only).localhost:8000/"
