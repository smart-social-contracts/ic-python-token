#!/usr/bin/env python3
"""
Integration tests for ICRC-1 token backend.
Calls the deployed canister with icp and reads its Candid replies.
"""

import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
from candid_text import parse_reply  # noqa: E402

# The identity entrypoint.sh deploys with; it owns the initial supply.
DEPLOYER = "test_deployer"
CANDID = os.path.join(
    os.path.dirname(__file__), "..", "..", "src", "token_backend", "token_backend.did"
)

# Colors for output
GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"

# Test tracking
passed = 0
failed = 0


def icp_call(
    method: str, args: str = "()", identity: str = None, candid: str = CANDID
) -> dict:
    """Call a canister method with icp and return the reply as Python values."""
    cmd = [
        "icp",
        "canister",
        "call",
        "token_backend",
        method,
        args,
        "--candid",
        candid,
        "--identity",
        identity or DEPLOYER,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"icp call failed: {result.stderr}")
        return {"error": result.stderr}

    try:
        return parse_reply(result.stdout)
    except ValueError:
        return {"raw": result.stdout.strip()}


def parse_nat(value):
    """Parse a nat value that may be a string with underscores or an int."""
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        # Only parse if it looks like a number (digits and underscores only)
        cleaned = value.replace("_", "")
        if cleaned.isdigit():
            return int(cleaned)
    return value


def get_principal(identity: str = None) -> str:
    """Get the principal for an identity."""
    cmd = ["icp", "identity", "principal", "--identity", identity or DEPLOYER]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout.strip()


def assert_equals(expected, actual, test_name: str):
    """Assert equality and track results. Handles nat values with underscores."""
    global passed, failed
    # Normalize both values for comparison
    exp_normalized = (
        parse_nat(expected) if isinstance(expected, (int, str)) else expected
    )
    act_normalized = parse_nat(actual) if isinstance(actual, (int, str)) else actual

    if exp_normalized == act_normalized:
        print(f"{GREEN}✓ {test_name}{RESET}")
        passed += 1
        return True
    else:
        print(f"{RED}✗ {test_name}{RESET}")
        print(f"  Expected: {expected}")
        print(f"  Actual: {actual}")
        failed += 1
        return False


def assert_contains(haystack, needle: str, test_name: str):
    """Assert that haystack contains needle."""
    global passed, failed
    haystack_str = str(haystack)
    if needle in haystack_str:
        print(f"{GREEN}✓ {test_name}{RESET}")
        passed += 1
        return True
    else:
        print(f"{RED}✗ {test_name}{RESET}")
        print(f"  Expected to contain: {needle}")
        print(f"  Actual: {haystack_str}")
        failed += 1
        return False


def assert_true(condition: bool, test_name: str):
    """Assert condition is true."""
    global passed, failed
    if condition:
        print(f"{GREEN}✓ {test_name}{RESET}")
        passed += 1
        return True
    else:
        print(f"{RED}✗ {test_name}{RESET}")
        failed += 1
        return False


def run_tests():
    """Run all integration tests."""
    # Get principals
    deployer = get_principal()
    alice = get_principal("test_alice")
    bob = get_principal("test_bob")
    charlie = get_principal("test_charlie")

    print(f"Deployer: {deployer}")
    print(f"Alice: {alice}")
    print(f"Bob: {bob}")
    print(f"Charlie: {charlie}")
    print()

    # ==========================================
    # ICRC-1 Query Tests
    # ==========================================
    print("--- ICRC-1 Query Tests ---")

    result = icp_call("icrc1_name")
    assert_equals("Simple Token", result, "icrc1_name returns correct name")

    result = icp_call("icrc1_symbol")
    assert_equals("SMPL", result, "icrc1_symbol returns correct symbol")

    result = icp_call("icrc1_decimals")
    assert_equals(8, result, "icrc1_decimals returns 8")

    result = icp_call("icrc1_fee")
    assert_equals(10000, result, "icrc1_fee returns 10000")

    result = icp_call("icrc1_total_supply")
    assert_equals(
        100000000000000000, result, "icrc1_total_supply returns initial supply"
    )

    result = icp_call("is_test_mode")
    assert_equals(True, result, "is_test_mode returns true")

    # ==========================================
    # Balance Tests
    # ==========================================
    print()
    print("--- Balance Tests ---")

    result = icp_call(
        "icrc1_balance_of",
        f'(record {{ owner = principal "{deployer}"; subaccount = null }})',
    )
    assert_equals(100000000000000000, result, "deployer has initial supply")

    result = icp_call(
        "icrc1_balance_of",
        f'(record {{ owner = principal "{alice}"; subaccount = null }})',
    )
    assert_equals(0, result, "alice has zero balance initially")

    # ==========================================
    # Transfer Tests
    # ==========================================
    print()
    print("--- Transfer Tests ---")

    transfer_amount = 100000000  # 1 token
    result = icp_call(
        "icrc1_transfer",
        f'(record {{ to = record {{ owner = principal "{alice}"; subaccount = null }}; amount = {transfer_amount} : nat; fee = null; memo = null; from_subaccount = null; created_at_time = null }})',
    )
    assert_true(
        isinstance(result, dict) and "Ok" in result,
        "transfer from deployer to alice succeeds",
    )

    result = icp_call(
        "icrc1_balance_of",
        f'(record {{ owner = principal "{alice}"; subaccount = null }})',
    )
    assert_equals(transfer_amount, result, "alice has correct balance after transfer")

    # ==========================================
    # Repeated Transfer Tests
    # ==========================================
    print()
    print("--- Repeated Transfer Tests ---")

    now = time.time_ns()
    day = 24 * 3600 * 10**9
    for created, outcome in (
        (now, "Ok"),
        (now, "Duplicate"),
        (now - 2 * day, "TooOld"),
        (now + day, "CreatedInFuture"),
    ):
        result = icp_call(
            "icrc1_transfer",
            f'(record {{ to = record {{ owner = principal "{deployer}"; subaccount = null }}; amount = 0 : nat; fee = null; memo = null; from_subaccount = null; created_at_time = opt ({created} : nat64) }})',
        )
        assert_contains(result, outcome, f"a dated transfer is answered {outcome}")

    # ==========================================
    # Subaccount Tests
    # ==========================================
    print()
    print("--- Subaccount Tests ---")

    # Use a simple subaccount blob
    subaccount_hex = "\\69\\6e\\76\\6f\\69\\63\\65\\31\\32\\33\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00\\00"
    subaccount_blob = f'blob "{subaccount_hex}"'

    result = icp_call(
        "icrc1_transfer",
        f'(record {{ to = record {{ owner = principal "{bob}"; subaccount = opt {subaccount_blob} }}; amount = 50000000 : nat; fee = null; memo = null; from_subaccount = null; created_at_time = null }})',
    )
    assert_true(
        isinstance(result, dict) and "Ok" in result,
        "transfer to subaccount succeeds",
    )

    result = icp_call(
        "icrc1_balance_of",
        f'(record {{ owner = principal "{bob}"; subaccount = opt {subaccount_blob} }})',
    )
    assert_equals(50000000, result, "subaccount has correct balance")

    # ==========================================
    # Insufficient Balance Tests
    # ==========================================
    print()
    print("--- Insufficient Balance Tests ---")

    result = icp_call(
        "icrc1_transfer",
        f'(record {{ to = record {{ owner = principal "{bob}"; subaccount = null }}; amount = 1000000 : nat; fee = null; memo = null; from_subaccount = null; created_at_time = null }})',
        identity="test_charlie",
    )
    assert_true(
        isinstance(result, dict) and "InsufficientFunds" in result.get("Err", {}),
        "transfer with insufficient balance fails with InsufficientFunds",
    )
    assert_equals(
        0,
        parse_nat(result["Err"]["InsufficientFunds"]["balance"]),
        "InsufficientFunds reports the sender balance",
    )

    # ==========================================
    # Amounts Written as Another Type
    # ==========================================
    print()
    print("--- Amounts Written as Another Type ---")

    alice_account = f'(record {{ owner = principal "{alice}"; subaccount = null }})'
    before = icp_call("icrc1_balance_of", alice_account)
    supply = icp_call("icrc1_total_supply")
    interface = open(CANDID).read()
    for kind, amount in (("int", "-50000000"), ("float64", "0.5")):
        with tempfile.NamedTemporaryFile("w", suffix=".did") as other:
            other.write(re.sub(r'("?amount"?) : nat\b', rf"\1 : {kind}", interface))
            other.flush()
            to_alice = (
                f'to = record {{ owner = principal "{alice}"; subaccount = null }}'
            )
            result = icp_call(
                "icrc1_transfer",
                f"(record {{ {to_alice}; amount = {amount} : {kind}; fee = null; memo = null; from_subaccount = null; created_at_time = null }})",
                "test_charlie",
                other.name,
            )
            assert_contains(result, "GenericError", f"transfer refuses {kind}")
            result = icp_call(
                "mint",
                f"(record {{ {to_alice}; amount = {amount} : {kind} }})",
                "test_charlie",
                other.name,
            )
            assert_contains(result, "whole number", f"mint refuses {kind}")
    assert_equals(
        before,
        icp_call("icrc1_balance_of", alice_account),
        "alice keeps her balance",
    )
    assert_equals(supply, icp_call("icrc1_total_supply"), "the supply stays the same")

    with tempfile.NamedTemporaryFile("w", suffix=".did") as other:
        other.write(re.sub(r"(subaccount) : opt blob", r"\1 : opt float64", interface))
        other.flush()
        result = icp_call(
            "icrc1_transfer",
            f'(record {{ to = record {{ owner = principal "{alice}"; subaccount = opt (1.5 : float64) }}; amount = 0 : nat; fee = null; memo = null; from_subaccount = null; created_at_time = null }})',
            candid=other.name,
        )
    assert_contains(result, "at most 32 bytes", "transfer refuses a float subaccount")
    for name, size, limit in (("memo", 65, 64), ("from_subaccount", 33, 32)):
        blob = "\\61" * size
        fields = {"memo": "null", "from_subaccount": "null", name: f'opt blob "{blob}"'}
        result = icp_call(
            "icrc1_transfer",
            f'(record {{ to = record {{ owner = principal "{alice}"; subaccount = null }}; amount = 0 : nat; fee = null; memo = {fields["memo"]}; from_subaccount = {fields["from_subaccount"]}; created_at_time = null }})',
        )
        assert_contains(
            result, f"at most {limit} bytes", f"transfer refuses a long {name}"
        )
    assert_equals(
        1, icp_call("get_transaction", "(1 : nat)")[0]["id"], "block 1 is block 1"
    )

    # ==========================================
    # Bad Fee Tests
    # ==========================================
    print()
    print("--- Bad Fee Tests ---")

    result = icp_call(
        "icrc1_transfer",
        f'(record {{ to = record {{ owner = principal "{bob}"; subaccount = null }}; amount = 1 : nat; fee = opt (1 : nat); memo = null; from_subaccount = null; created_at_time = null }})',
    )
    assert_true(
        isinstance(result, dict) and "BadFee" in result.get("Err", {}),
        "transfer with a wrong fee fails with BadFee",
    )
    assert_equals(
        10000,
        parse_nat(result["Err"]["BadFee"]["expected_fee"]),
        "BadFee reports the expected fee",
    )

    # ==========================================
    # Mint Tests (Test Mode)
    # ==========================================
    print()
    print("--- Mint Tests (Test Mode) ---")

    mint_amount = 500000000
    result = icp_call(
        "mint",
        f'(record {{ to = record {{ owner = principal "{charlie}"; subaccount = null }}; amount = {mint_amount} : nat }})',
        identity="test_charlie",
    )
    assert_true(
        isinstance(result, dict) and result.get("success") == True,
        "mint in test mode succeeds",
    )

    result = icp_call(
        "icrc1_balance_of",
        f'(record {{ owner = principal "{charlie}"; subaccount = null }})',
    )
    assert_equals(mint_amount, result, "charlie has minted tokens")

    # ==========================================
    # Transfer from Minted Tokens
    # ==========================================
    print()
    print("--- Transfer from Minted Tokens ---")

    charlie_transfer = 100000000
    result = icp_call(
        "icrc1_transfer",
        f'(record {{ to = record {{ owner = principal "{alice}"; subaccount = null }}; amount = {charlie_transfer} : nat; fee = null; memo = null; from_subaccount = null; created_at_time = null }})',
        identity="test_charlie",
    )
    assert_true(
        isinstance(result, dict) and "Ok" in result,
        "charlie can transfer minted tokens",
    )

    # Alice should now have 100_000_000 + 100_000_000 = 200_000_000
    result = icp_call(
        "icrc1_balance_of",
        f'(record {{ owner = principal "{alice}"; subaccount = null }})',
    )
    assert_equals(200000000, result, "alice received tokens from charlie")

    # ==========================================
    # Metadata Tests
    # ==========================================
    print()
    print("--- Metadata Tests ---")

    result = icp_call("get_token_info")
    assert_true(isinstance(result, dict), "get_token_info returns dict")
    assert_equals("Simple Token", result.get("name"), "get_token_info has correct name")
    assert_equals("SMPL", result.get("symbol"), "get_token_info has correct symbol")

    result = icp_call("get_owner")
    assert_equals(deployer, result, "get_owner returns deployer principal")

    # ==========================================
    # Transaction History Tests
    # ==========================================
    print()
    print("--- Transaction History Tests ---")

    result = icp_call(
        "get_account_transactions",
        f'(record {{ account = record {{ owner = principal "{alice}"; subaccount = null }}; start = null; max_results = 10 : nat }})',
    )
    assert_true(
        "Ok" in str(result) or isinstance(result, dict),
        "get_account_transactions returns result",
    )

    result = icp_call("get_transactions", "(0 : nat, 10 : nat)")
    assert_true(isinstance(result, dict), "get_transactions returns dict")
    assert_true(
        "transactions" in result or "transactions" in str(result),
        "get_transactions has transactions",
    )

    result = icp_call("get_top_holders", "(5 : nat)")
    assert_true(
        isinstance(result, list) or "address" in str(result),
        "get_top_holders returns holders",
    )

    result = icp_call("get_token_distribution")
    assert_true(isinstance(result, dict), "get_token_distribution returns dict")

    # ==========================================
    # Summary
    # ==========================================
    print()
    print("==========================================")
    total = passed + failed
    if failed == 0:
        print(f"  {GREEN}All {total} tests passed! ✓{RESET}")
        return 0
    else:
        print(f"  {RED}{failed}/{total} tests failed{RESET}")
        return 1


if __name__ == "__main__":
    sys.exit(run_tests())
