#!/bin/bash
# Build the Token canisters and gather their release artifacts
# Usage: ./token/scripts/build_canister.sh [output_dir]

set -e

OUTPUT_DIR="${1:-artifacts}"

# Navigate to the token dir if we're at repo root
if [ -d "token/src" ]; then
    cd token
    # Adjust output dir for relative paths
    if [[ "$OUTPUT_DIR" != /* ]]; then
        OUTPUT_DIR="../$OUTPUT_DIR"
    fi
fi

mkdir -p "$OUTPUT_DIR"

# Backend: the Basilisk wasm and its interface (the build icp.yaml runs)
echo "Building token_backend canister..."
# PYTHONHASHSEED=4: basilisk orders the lifecycle hooks from a Python set (build_wasm_binary_or_exit.py:88,123),
# so the module depends on the hash seed. Seed 4 gives v0.7.0-rc1's module
# 70bd27987a13a39deed8c92f18ea23353d09da306e2c8a9c7c75770d86385516. Remove it once basilisk sorts them.
PYTHONHASHSEED=4 CANISTER_CANDID_PATH=src/token_backend/token_backend.did python -m basilisk token_backend src/token_backend/src/main.py
sha256sum .basilisk/token_backend/token_backend.wasm
cp .basilisk/token_backend/token_backend.wasm "$OUTPUT_DIR/"
cp src/token_backend/token_backend.did "$OUTPUT_DIR/"
gzip -kf "$OUTPUT_DIR/token_backend.wasm"

# Frontend: the built site. The asset canister that serves it is a stock one,
# which icp installs from its recipe (icp.yaml).
echo "Building token_frontend..."
(cd src/token_frontend && npm install && npm run build)
tar -czf "$OUTPUT_DIR/token_frontend_dist.tar.gz" -C src/token_frontend/dist .

# Build info
echo "Build Date: $(date -u)" > "$OUTPUT_DIR/BUILD_INFO.txt"
echo "Git SHA: $(git rev-parse HEAD 2>/dev/null || echo 'unknown')" >> "$OUTPUT_DIR/BUILD_INFO.txt"

echo "✅ artifacts built successfully:"
ls -la "$OUTPUT_DIR/"
