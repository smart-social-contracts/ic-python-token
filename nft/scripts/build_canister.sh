#!/bin/bash
# Build the NFT canisters and gather their release artifacts
# Usage: ./nft/scripts/build_canister.sh [output_dir]

set -e

OUTPUT_DIR="${1:-artifacts}"

# Navigate to the nft dir if we're at repo root
if [ -d "nft/src" ]; then
    cd nft
    # Adjust output dir for relative paths
    if [[ "$OUTPUT_DIR" != /* ]]; then
        OUTPUT_DIR="../$OUTPUT_DIR"
    fi
fi

mkdir -p "$OUTPUT_DIR"

# Backend: the Basilisk wasm and its interface (the build icp.yaml runs)
echo "Building nft_backend canister..."
CANISTER_CANDID_PATH=src/nft_backend/nft_backend.did python -m basilisk nft_backend src/nft_backend/src/main.py
cp .basilisk/nft_backend/nft_backend.wasm "$OUTPUT_DIR/"
cp src/nft_backend/nft_backend.did "$OUTPUT_DIR/"
gzip -kf "$OUTPUT_DIR/nft_backend.wasm"

# Frontend: the built site. The asset canister that serves it is a stock one,
# which icp installs from its recipe (icp.yaml).
echo "Building nft_frontend..."
(cd src/nft_frontend && npm install && npm run build)
tar -czf "$OUTPUT_DIR/nft_frontend_dist.tar.gz" -C src/nft_frontend/dist .

# Build info
echo "NFT Build Date: $(date -u)" >> "$OUTPUT_DIR/BUILD_INFO.txt"

echo "✅ NFT artifacts built successfully:"
ls -la "$OUTPUT_DIR/"nft_*
