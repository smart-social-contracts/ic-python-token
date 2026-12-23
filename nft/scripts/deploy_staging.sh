#!/bin/bash
# Deploy the NFT canisters to staging (mainnet), with the current icp identity
# Requires: an identity with cycles, and the staging canisters in .icp/data/mappings/staging.ids.json
# Usage: ./nft/scripts/deploy_staging.sh [--reinstall]

set -e

MODE=()
for arg in "$@"; do
    case $arg in
        --reinstall)
            MODE=(--mode reinstall)
            ;;
    esac
done

# Navigate to the nft dir if we're at repo root
if [ -d "nft/src" ]; then
    cd nft
fi

echo "🚀 Deploying to staging..."
if [ ${#MODE[@]} -gt 0 ]; then
    echo "⚠️  REINSTALL MODE: All canister state will be cleared!"
fi
echo "Using identity: $(icp identity default)"

# The canisters are created by hand (creation is expensive); deploys only install into them.
if [ ! -f ".icp/data/mappings/staging.ids.json" ]; then
    echo "❌ Error: .icp/data/mappings/staging.ids.json not found. Canisters must be created manually first."
    exit 1
fi
echo "✓ Found existing staging canister IDs"

echo "Installing Python dependencies..."
pip install -q -r requirements.txt

echo "Deploying nft_backend..."
icp deploy nft_backend -e staging "${MODE[@]}" --no-create --yes

BACKEND_ID=$(icp canister status nft_backend -e staging --id-only)
# The frontend finds its backend through this id when it is built.
export CANISTER_ID_NFT_BACKEND="$BACKEND_ID"
echo "Deploying nft_frontend..."
icp deploy nft_frontend -e staging "${MODE[@]}" --no-create --yes
FRONTEND_ID=$(icp canister status nft_frontend -e staging --id-only)

echo ""
echo "✅ Deployment to staging successful!"
echo ""
echo "Backend canister:  $BACKEND_ID"
echo "Frontend canister: $FRONTEND_ID"
echo ""
echo "Frontend URL: https://${FRONTEND_ID}.icp0.io/"
echo ""

# Verify deployment
echo "Verifying deployment..."
icp canister call nft_backend icrc7_name '()' -e staging
icp canister call nft_backend icrc7_symbol '()' -e staging
