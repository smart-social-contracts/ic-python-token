#!/usr/bin/env python3
"""
Integration tests for ICRC-7/ICRC-37 NFT backend.
Calls the deployed canister with icp and reads its Candid replies.
"""

import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
from candid_text import parse_reply  # noqa: E402

# The identity entrypoint.sh deploys with; it is the collection's owner.
DEPLOYER = "test_deployer"
CANDID = os.path.join(
    os.path.dirname(__file__), "..", "..", "src", "nft_backend", "nft_backend.did"
)

# Colors for output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"

# Test tracking
passed = 0
failed = 0
xfailed = 0

# Expected to fail until ic-python-token#7 is fixed: icrc37_approve_collection traps, because a
# transaction's `kind` holds at most 16 characters and "approve_collection" has 18. The other three
# need that approval. Strict, like pytest's xfail(strict=True): a listed test that passes, or that
# never runs, fails the run, so the list goes when #7 is fixed.
XFAIL_ISSUE_7 = {
    "charlie approves deployer for collection",
    "deployer transfers NFT #1 from charlie to alice using collection approval",
    "NFT #1 is now owned by alice",
    "alice owns NFT #1 and #3",
}
seen = set()


class CallFailed:
    """What icp_call returns for a call that failed. No assertion matches it: it contains nothing,
    has no length, equals nothing, and its text holds none of the words the tests look for. (A dict
    with icp's error text matched "Err" in "Error: ..." and was never empty.)"""

    def __init__(self, stderr: str):
        self.stderr = stderr

    def __str__(self):
        return "<call failed>"

    __repr__ = __str__

    def __len__(self):
        return 0

    def __iter__(self):
        return iter(())

    def __contains__(self, item):
        return False

    def __eq__(self, other):
        return False

    __hash__ = None


def icp_call(
    method: str, args: str = "()", identity: str = None, candid: str = CANDID
):
    """Call a canister method with icp and return the reply as Python values."""
    cmd = [
        "icp",
        "canister",
        "call",
        "nft_backend",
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
        return CallFailed(result.stderr)

    try:
        return parse_reply(result.stdout)
    except ValueError:
        return {"raw": result.stdout.strip()}


def parse_nat(value):
    """Parse a nat value that may be a string with underscores or an int."""
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        cleaned = value.replace("_", "")
        if cleaned.isdigit():
            return int(cleaned)
    return value


def get_principal(identity: str = None) -> str:
    """Get the principal for an identity. Stops the run if icp fails or prints none: an empty
    principal would make every "owned by" check pass."""
    name = identity or DEPLOYER
    cmd = ["icp", "identity", "principal", "--identity", name]
    result = subprocess.run(cmd, capture_output=True, text=True)
    principal = result.stdout.strip()
    if result.returncode != 0 or not principal:
        sys.exit(
            f"cannot read the principal of {name}: {result.stderr.strip() or 'icp printed none'}"
        )
    return principal


def record(ok: bool, test_name: str, details=()) -> bool:
    """Count one result, and print it with its details when it failed."""
    global passed, failed, xfailed
    seen.add(test_name)
    if test_name in XFAIL_ISSUE_7:
        if ok:
            print(
                f"{RED}✗ {test_name}: passed, but XFAIL_ISSUE_7 expects it to fail{RESET}"
            )
            print("  If #7 is fixed, take it out of XFAIL_ISSUE_7.")
            failed += 1
            return ok
        print(f"{YELLOW}x {test_name} (expected to fail: ic-python-token#7){RESET}")
        xfailed += 1
        return ok
    if ok:
        print(f"{GREEN}✓ {test_name}{RESET}")
        passed += 1
    else:
        print(f"{RED}✗ {test_name}{RESET}")
        for line in details:
            print(f"  {line}")
        failed += 1
    return ok


def fail_unrun_xfails():
    """Fail each XFAIL_ISSUE_7 test that never ran: a renamed or removed test leaves the list too."""
    global failed
    for name in sorted(XFAIL_ISSUE_7 - seen):
        print(f"{RED}✗ {name}: in XFAIL_ISSUE_7 but never ran{RESET}")
        failed += 1


def assert_equals(expected, actual, test_name: str):
    """Assert equality and track results."""
    exp_normalized = (
        parse_nat(expected) if isinstance(expected, (int, str)) else expected
    )
    act_normalized = parse_nat(actual) if isinstance(actual, (int, str)) else actual
    return record(
        exp_normalized == act_normalized,
        test_name,
        [f"Expected: {expected}", f"Actual: {actual}"],
    )


def assert_contains(haystack, needle: str, test_name: str):
    """Assert that haystack contains needle."""
    haystack_str = str(haystack)
    return record(
        needle in haystack_str,
        test_name,
        [f"Expected to contain: {needle}", f"Actual: {haystack_str}"],
    )


def assert_true(condition: bool, test_name: str):
    """Assert condition is true."""
    return record(bool(condition), test_name)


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
    # ICRC-7 Query Tests
    # ==========================================
    print("--- ICRC-7 Query Tests ---")

    result = icp_call("icrc7_name")
    assert_equals("Test NFT Collection", result, "icrc7_name returns correct name")

    result = icp_call("icrc7_symbol")
    assert_equals("TNFT", result, "icrc7_symbol returns correct symbol")

    result = icp_call("icrc7_total_supply")
    assert_equals(0, result, "icrc7_total_supply is 0 initially")

    result = icp_call("icrc7_supply_cap")
    assert_true(
        result is None or result == [] or "null" in str(result),
        "icrc7_supply_cap is null (no cap)",
    )

    result = icp_call("icrc7_supported_standards")
    assert_contains(result, "ICRC-7", "supported standards includes ICRC-7")
    assert_contains(result, "ICRC-37", "supported standards includes ICRC-37")

    # ==========================================
    # Mint Tests
    # ==========================================
    print()
    print("--- Mint Tests ---")

    # Mint NFT #1 to alice
    result = icp_call(
        "mint",
        f'(record {{ token_id = 1 : nat; owner = record {{ owner = principal "{alice}"; subaccount = null }}; metadata = opt vec {{ record {{ "name"; variant {{ Text = "Alice NFT" }} }} }} }})',
    )
    assert_contains(result, "Ok", "mint NFT #1 to alice succeeds")

    # Mint NFT #2 to bob
    result = icp_call(
        "mint",
        f'(record {{ token_id = 2 : nat; owner = record {{ owner = principal "{bob}"; subaccount = null }}; metadata = opt vec {{ record {{ "name"; variant {{ Text = "Bob NFT" }} }} }} }})',
    )
    assert_contains(result, "Ok", "mint NFT #2 to bob succeeds")

    # Mint NFT #3 to alice
    result = icp_call(
        "mint",
        f'(record {{ token_id = 3 : nat; owner = record {{ owner = principal "{alice}"; subaccount = null }}; metadata = null }})',
    )
    assert_contains(result, "Ok", "mint NFT #3 to alice succeeds")

    # Verify total supply
    result = icp_call("icrc7_total_supply")
    assert_equals(3, result, "icrc7_total_supply is 3 after minting")

    # Try to mint duplicate token ID
    result = icp_call(
        "mint",
        f'(record {{ token_id = 1 : nat; owner = record {{ owner = principal "{charlie}"; subaccount = null }}; metadata = null }})',
    )
    assert_contains(result, "Err", "mint duplicate token ID fails")

    # ==========================================
    # Ownership Tests
    # ==========================================
    print()
    print("--- Ownership Tests ---")

    result = icp_call("icrc7_owner_of", "(1 : nat)")
    assert_contains(result, alice, "NFT #1 is owned by alice")

    result = icp_call("icrc7_owner_of", "(2 : nat)")
    assert_contains(result, bob, "NFT #2 is owned by bob")

    result = icp_call("icrc7_owner_of", "(999 : nat)")
    assert_true(
        result is None or result == [] or "null" in str(result),
        "non-existent token returns null",
    )

    # ==========================================
    # Balance Tests
    # ==========================================
    print()
    print("--- Balance Tests ---")

    result = icp_call(
        "icrc7_balance_of",
        f'(record {{ owner = principal "{alice}"; subaccount = null }})',
    )
    assert_equals(2, result, "alice has 2 NFTs")

    result = icp_call(
        "icrc7_balance_of",
        f'(record {{ owner = principal "{bob}"; subaccount = null }})',
    )
    assert_equals(1, result, "bob has 1 NFT")

    result = icp_call(
        "icrc7_balance_of",
        f'(record {{ owner = principal "{charlie}"; subaccount = null }})',
    )
    assert_equals(0, result, "charlie has 0 NFTs")

    # ==========================================
    # Token Listing Tests
    # ==========================================
    print()
    print("--- Token Listing Tests ---")

    result = icp_call("icrc7_tokens", "(null, null)")
    assert_true(isinstance(result, list), "icrc7_tokens returns a list")
    assert_true(len(result) == 3, "icrc7_tokens returns 3 tokens")

    result = icp_call(
        "icrc7_tokens_of",
        f'(record {{ owner = principal "{alice}"; subaccount = null }}, null, null)',
    )
    assert_true(isinstance(result, list), "icrc7_tokens_of returns a list")
    assert_true(len(result) == 2, "alice owns 2 tokens")

    # ==========================================
    # Transfer Tests
    # ==========================================
    print()
    print("--- ICRC-7 Transfer Tests ---")

    # Alice transfers NFT #1 to charlie
    result = icp_call(
        "icrc7_transfer",
        f'(vec {{ record {{ from_subaccount = null; to = record {{ owner = principal "{charlie}"; subaccount = null }}; token_id = 1 : nat; memo = null; created_at_time = null }} }})',
        identity="test_alice",
    )
    assert_contains(result, "Ok", "alice transfers NFT #1 to charlie")

    # Verify ownership changed
    result = icp_call("icrc7_owner_of", "(1 : nat)")
    assert_contains(result, charlie, "NFT #1 is now owned by charlie")

    # Try transfer without ownership (alice tries to transfer #2 which belongs to bob)
    result = icp_call(
        "icrc7_transfer",
        f'(vec {{ record {{ from_subaccount = null; to = record {{ owner = principal "{charlie}"; subaccount = null }}; token_id = 2 : nat; memo = null; created_at_time = null }} }})',
        identity="test_alice",
    )
    assert_contains(result, "Err", "transfer without ownership fails")

    # ==========================================
    # ICRC-37 Approval Tests
    # ==========================================
    print()
    print("--- ICRC-37 Approval Tests ---")

    # Bob approves alice to transfer NFT #2
    result = icp_call(
        "icrc37_approve_tokens",
        f'(vec {{ record {{ token_id = 2 : nat; approval_info = record {{ spender = record {{ owner = principal "{alice}"; subaccount = null }}; from_subaccount = null; expires_at = null; memo = null; created_at_time = null }} }} }})',
        identity="test_bob",
    )
    assert_contains(result, "Ok", "bob approves alice for NFT #2")

    # Check approval
    result = icp_call(
        "icrc37_is_approved",
        f'(record {{ owner = principal "{alice}"; subaccount = null }}, null, 2 : nat)',
    )
    assert_true(
        result == True or result == "true" or str(result) == "True",
        "alice is approved for NFT #2",
    )

    # Charlie is not approved
    result = icp_call(
        "icrc37_is_approved",
        f'(record {{ owner = principal "{charlie}"; subaccount = null }}, null, 2 : nat)',
    )
    assert_true(
        result == False or result == "false" or str(result) == "False",
        "charlie is not approved for NFT #2",
    )

    # ==========================================
    # ICRC-37 Transfer From Tests
    # ==========================================
    print()
    print("--- ICRC-37 Transfer From Tests ---")

    # Alice uses approval to transfer NFT #2 from bob to charlie
    result = icp_call(
        "icrc37_transfer_from",
        f'(vec {{ record {{ spender_subaccount = null; from = record {{ owner = principal "{bob}"; subaccount = null }}; to = record {{ owner = principal "{charlie}"; subaccount = null }}; token_id = 2 : nat; memo = null; created_at_time = null }} }})',
        identity="test_alice",
    )
    assert_contains(result, "Ok", "alice transfers NFT #2 from bob to charlie")

    # Verify ownership changed
    result = icp_call("icrc7_owner_of", "(2 : nat)")
    assert_contains(result, charlie, "NFT #2 is now owned by charlie")

    # Transfer from without approval fails
    result = icp_call(
        "icrc37_transfer_from",
        f'(vec {{ record {{ spender_subaccount = null; from = record {{ owner = principal "{charlie}"; subaccount = null }}; to = record {{ owner = principal "{alice}"; subaccount = null }}; token_id = 1 : nat; memo = null; created_at_time = null }} }})',
        identity="test_bob",
    )
    assert_contains(result, "Err", "transfer_from without approval fails")

    # ==========================================
    # Collection Approval Tests
    # ==========================================
    print()
    print("--- Collection Approval Tests ---")

    # Charlie approves deployer for all tokens
    result = icp_call(
        "icrc37_approve_collection",
        f'(vec {{ record {{ approval_info = record {{ spender = record {{ owner = principal "{deployer}"; subaccount = null }}; from_subaccount = null; expires_at = null; memo = null; created_at_time = null }} }} }})',
        identity="test_charlie",
    )
    assert_contains(result, "Ok", "charlie approves deployer for collection")

    # Deployer can now transfer any of charlie's NFTs
    result = icp_call(
        "icrc37_transfer_from",
        f'(vec {{ record {{ spender_subaccount = null; from = record {{ owner = principal "{charlie}"; subaccount = null }}; to = record {{ owner = principal "{alice}"; subaccount = null }}; token_id = 1 : nat; memo = null; created_at_time = null }} }})',
    )
    assert_contains(
        result,
        "Ok",
        "deployer transfers NFT #1 from charlie to alice using collection approval",
    )

    # Verify ownership
    result = icp_call("icrc7_owner_of", "(1 : nat)")
    assert_contains(result, alice, "NFT #1 is now owned by alice")

    # ==========================================
    # Transaction History Tests
    # ==========================================
    print()
    print("--- Transaction History Tests ---")

    result = icp_call("get_transactions", "(0 : nat, 20 : nat)")
    assert_true(isinstance(result, list), "get_transactions returns a list")
    assert_true(len(result) > 0, "transaction history is not empty")

    # ==========================================
    # Final State Verification
    # ==========================================
    print()
    print("--- Final State Verification ---")

    # Alice should own NFT #1 and #3
    result = icp_call(
        "icrc7_tokens_of",
        f'(record {{ owner = principal "{alice}"; subaccount = null }}, null, null)',
    )
    assert_true(1 in result and 3 in result, "alice owns NFT #1 and #3")

    # Charlie should own NFT #2
    result = icp_call(
        "icrc7_tokens_of",
        f'(record {{ owner = principal "{charlie}"; subaccount = null }}, null, null)',
    )
    assert_true(2 in result, "charlie owns NFT #2")

    # Bob should own nothing
    result = icp_call(
        "icrc7_balance_of",
        f'(record {{ owner = principal "{bob}"; subaccount = null }})',
    )
    assert_equals(0, result, "bob has 0 NFTs after transfers")

    # ==========================================
    # Token ID Tests
    # ==========================================
    print()
    print("--- Token ID Tests ---")

    to_bob = f'owner = record {{ owner = principal "{bob}"; subaccount = null }}; metadata = null'
    result = icp_call("mint", f"(record {{ token_id = 40 : nat; {to_bob} }})")
    assert_contains(result, "Ok", "mint NFT #40 as the fourth token succeeds")
    assert_contains(
        icp_call("icrc7_owner_of", "(40 : nat)"), bob, "NFT #40 is owned by bob"
    )
    result = icp_call("icrc7_owner_of", "(4 : nat)")
    assert_true(result is None or result == [], "NFT #4 is not NFT #40, the fourth")
    result = icp_call("mint", f"(record {{ token_id = 4 : nat; {to_bob} }})")
    assert_contains(result, "Ok", "mint NFT #4 succeeds")

    with tempfile.NamedTemporaryFile("w", suffix=".did") as other:
        interface = open(CANDID).read()
        other.write(interface.replace("token_id : nat; owner", "token_id : int; owner"))
        other.flush()
        result = icp_call(
            "mint", f"(record {{ token_id = -5 : int; {to_bob} }})", candid=other.name
        )
    assert_contains(result, "not negative", "mint refuses a negative token ID")
    assert_equals(5, icp_call("icrc7_total_supply"), "icrc7_total_supply is 5")

    # ==========================================
    # Summary
    # ==========================================
    print()
    print("==========================================")
    fail_unrun_xfails()
    total = passed + failed + xfailed
    expected = f", {xfailed} expected to fail (#7)" if xfailed else ""
    if failed == 0:
        print(f"  {GREEN}{passed}/{total} tests passed{expected} ✓{RESET}")
        return 0
    else:
        print(f"  {RED}{failed}/{total} tests failed{expected}{RESET}")
        return 1


if __name__ == "__main__":
    sys.exit(run_tests())
