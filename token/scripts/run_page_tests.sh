#!/bin/bash
# Test the token page in a browser, on a local icp-cli network of its own with Internet Identity, recorded on video
# (src/token_frontend/test-results/).
# Usage: TOKEN_WASM=<token_backend.wasm> [PORT=8128] [SLOW_MO=<ms>] ./token/scripts/run_page_tests.sh
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${PORT:-8128}"
WASM="$(realpath "${TOKEN_WASM:-.basilisk/token_backend/token_backend.wasm}")"
NET="$(mktemp -d)"
in_net() { icp "$@" --project-root-override "$NET"; }
trap 'in_net network stop local >/dev/null 2>&1 || true; rm -rf "$NET"' EXIT

(cd src/token_frontend && npm run build)
cp -r src/token_frontend/dist "$NET/dist"
cat > "$NET/icp.yaml" <<YAML
networks:
  - {name: local, mode: managed, ii: true, gateway: {bind: 127.0.0.1, port: $PORT}}
environments:
  - {name: local, network: local}
canisters:
  - {name: token_backend, recipe: {type: "@dfinity/prebuilt@v2.0.0", configuration: {path: $WASM}}}
  - {name: other_backend, recipe: {type: "@dfinity/prebuilt@v2.0.0", configuration: {path: $WASM}}}
  - {name: token_frontend, recipe: {type: "@dfinity/asset-canister@v2.2.0", configuration: {dir: dist}}}
YAML
in_net network start -d local

ledger() {
  in_net deploy "$1" -e local --yes --args "(record { name = \"$2\"; symbol = \"$3\"; decimals = 8 : nat8;
    total_supply = 0 : nat; fee = 10_000 : nat; test = opt true })"
}
ledger token_backend "Test money" TEST
ledger other_backend "Other token" OTHER
id() { in_net canister status "$1" -e local --id-only; }
export TOKEN_BACKEND="$(id token_backend)" OTHER_BACKEND="$(id other_backend)" NETWORK_URL="http://localhost:$PORT"
echo "globalThis.__CANISTER_IDS = {\"token_backend\": \"$TOKEN_BACKEND\", \"internet_identity\": \"http://id.ai.localhost:$PORT\"};" \
  > "$NET/dist/canister_ids.js"
in_net deploy token_frontend -e local --yes
export PAGE_URL="http://$(id token_frontend).localhost:$PORT"

cd src/token_frontend
npx playwright test
