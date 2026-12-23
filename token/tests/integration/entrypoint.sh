#!/bin/bash
# Integration tests entrypoint for ICRC-1 token backend
# Starts a local icp-cli network, deploys the canister, then runs the Python tests
#
# Usage: ./tests/integration/entrypoint.sh

set -e
set -x

echo "=========================================="
echo "  ICRC-1 Token Integration Tests"
echo "=========================================="

echo "Installing dependencies..."
pip install -q -r requirements.txt

# Before the network starts: it funds every identity that exists when it starts.
echo "Setting up test identities..."
for name in test_deployer test_alice test_bob test_charlie; do
  icp identity new "$name" --storage plaintext >/dev/null 2>&1 || true
done

echo "Starting the local network..."
icp network start -d

echo "Deploying token_backend..."
INIT_ARG='(record { name = "Simple Token"; symbol = "SMPL"; decimals = 8 : nat8; total_supply = 100000000000000000 : nat; fee = 10000 : nat; test = opt true })'
icp deploy token_backend --identity test_deployer --args "$INIT_ARG" --yes

echo ""
echo "=========================================="
echo "  Running Python Tests"
echo "=========================================="
echo ""

set +e
python tests/integration/test_token.py
TEST_EXIT_CODE=$?
set -e

echo ""
echo "Stopping the local network..."
icp network stop

exit $TEST_EXIT_CODE
