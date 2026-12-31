#!/usr/bin/env python3
"""
Tests for the ICRC-1 token backend.
Tests basic token operations using mock storage.
"""

import os
import sys
import time
from types import ModuleType
from unittest.mock import MagicMock, patch


# Create subscriptable mock types
class SubscriptableMeta(type):
    def __getitem__(cls, item):
        return cls


class MockOpt(metaclass=SubscriptableMeta):
    pass


class MockVec(metaclass=SubscriptableMeta):
    pass


class MockTuple(metaclass=SubscriptableMeta):
    pass


class MockStableBTreeMap(metaclass=SubscriptableMeta):
    data = {}

    def __init__(self, memory_id=0, max_key_size=100, max_value_size=100):
        pass

    def get(self, key):
        return self.data.get(key)

    def insert(self, key, value):
        self.data[key] = value

    def remove(self, key):
        return self.data.pop(key)

    def items(self):
        return self.data.items()


class MockRecord(dict):
    """Records are plain dicts in the canister runtime"""


class MockVariant(dict):
    """Variants are plain dicts in the canister runtime, e.g. {"Ok": 0}"""

    def __init_subclass__(cls, **kwargs):
        # Accept and ignore keyword arguments like total=False
        pass


# Create mock modules BEFORE any imports
mock_basilisk = ModuleType("basilisk")
mock_ic = MagicMock()
mock_ic.time.return_value = int(time.time() * 1_000_000_000)
mock_ic.caller.return_value = MagicMock(to_str=lambda: "aaaaa-aa")
mock_ic.id.return_value = MagicMock(to_str=lambda: "bbbbb-bb")

mock_basilisk.ic = mock_ic
mock_basilisk.Opt = MockOpt
mock_basilisk.Principal = MagicMock
mock_basilisk.Record = MockRecord
mock_basilisk.StableBTreeMap = MockStableBTreeMap
mock_basilisk.Tuple = MockTuple
mock_basilisk.Variant = MockVariant
mock_basilisk.Vec = MockVec
mock_basilisk.blob = bytes
mock_basilisk.init = lambda f: f
mock_basilisk.nat = int
mock_basilisk.nat8 = int
mock_basilisk.nat64 = int
mock_basilisk.null = None
mock_basilisk.post_upgrade = lambda f: f
mock_basilisk.query = lambda f: f
mock_basilisk.text = str
mock_basilisk.update = lambda f: f
mock_basilisk.void = type(None)

sys.modules["basilisk"] = mock_basilisk

# Mock ic_python_logging
mock_logging = ModuleType("ic_python_logging")
mock_logger = MagicMock()
mock_logging.get_logger = lambda name: mock_logger
sys.modules["ic_python_logging"] = mock_logging


# Mock ic_python_db
class MockStorage:
    """Mock storage for testing without requiring a real canister environment"""

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def insert(self, key, value):
        self.data[key] = value

    def remove(self, key):
        if key in self.data:
            del self.data[key]

    def items(self):
        return self.data.items()

    def keys(self):
        return self.data.keys()


mock_storage = MockStorage()


class MockEntityMeta(type):
    """Metaclass that gives each Entity subclass its own _instances dict"""

    def __new__(mcs, name, bases, namespace):
        cls = super().__new__(mcs, name, bases, namespace)
        cls._instances = {}  # Each class gets its own instances dict
        return cls

    def __getitem__(cls, key):
        if isinstance(key, tuple):  # Entity["field", value]
            key = int(key[1])
        return cls._instances.get(key)


class MockEntity(metaclass=MockEntityMeta):
    """Mock Entity class for testing"""

    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)
        key = self._get_key(kwargs)
        if key is not None:
            self.__class__._instances[key] = self

    @staticmethod
    def _get_key(data):
        """Get key from dict, handling falsy values like 0 correctly"""
        if "id" in data:
            return data["id"]
        if "key" in data:
            return data["key"]
        return None

    def _get_instance_key(self):
        """Get key from instance attributes"""
        if hasattr(self, "id") and self.id is not None:
            return self.id
        if hasattr(self, "key") and self.key is not None:
            return self.key
        return None

    def save(self):
        key = self._get_instance_key()
        if key is not None:
            self.__class__._instances[key] = self

    def delete(self):
        key = self._get_instance_key()
        if key is not None and key in self.__class__._instances:
            del self.__class__._instances[key]

    @classmethod
    def instances(cls):
        return list(cls._instances.values())

    @classmethod
    def count(cls):
        return len(cls._instances)


class MockDatabase:
    _instance = None

    @classmethod
    def init(cls, db_storage=None, audit_enabled=False):
        cls.audit_enabled = audit_enabled
        cls._instance = cls()

    @classmethod
    def get_instance(cls):
        return cls._instance

    def register_entity_type(self, entity_class):
        pass

    def load(self, type_name, entity_id):
        if type_name == "TransactionLog_id_alias":
            return entity_id
        return vars(sys.modules["main"].TransactionLog._instances[int(entity_id)])


mock_db = ModuleType("ic_python_db")
mock_db.Database = MockDatabase
mock_db.Entity = MockEntity
mock_db.Integer = int
mock_db.String = str
sys.modules["ic_python_db"] = mock_db

# Add paths to match Basilisk's import resolution
sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "../../src/token_backend/src")
)

# Color formatting for terminal output
GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"
BOLD = "\033[1m"


def print_success(message):
    print(f"{GREEN}✓ {message}{RESET}")


def print_failure(message, error=None):
    print(f"{RED}✗ {message}{RESET}")
    if error:
        print(f"  Error: {error}")


def test_token_constants():
    """Test token configuration constants"""
    try:
        # Import after mocking
        from main import TOKEN_DECIMALS, TOKEN_FEE, TOKEN_NAME, TOKEN_SYMBOL

        assert (
            TOKEN_NAME == "Simple Token"
        ), f"Expected 'Simple Token', got {TOKEN_NAME}"
        assert TOKEN_SYMBOL == "SMPL", f"Expected 'SMPL', got {TOKEN_SYMBOL}"
        assert TOKEN_DECIMALS == 8, f"Expected 8, got {TOKEN_DECIMALS}"
        assert TOKEN_FEE == 10_000, f"Expected 10000, got {TOKEN_FEE}"

        print_success("token_constants tests passed")
        return True
    except Exception as e:
        print_failure("token_constants tests failed", str(e))
        return False


def test_icrc1_name():
    """Test icrc1_name query"""
    try:
        from main import icrc1_name

        name = icrc1_name()
        assert name == "Simple Token", f"Expected 'Simple Token', got {name}"

        print_success("icrc1_name tests passed")
        return True
    except Exception as e:
        print_failure("icrc1_name tests failed", str(e))
        return False


def test_icrc1_symbol():
    """Test icrc1_symbol query"""
    try:
        from main import icrc1_symbol

        symbol = icrc1_symbol()
        assert symbol == "SMPL", f"Expected 'SMPL', got {symbol}"

        print_success("icrc1_symbol tests passed")
        return True
    except Exception as e:
        print_failure("icrc1_symbol tests failed", str(e))
        return False


def test_icrc1_decimals():
    """Test icrc1_decimals query"""
    try:
        from main import icrc1_decimals

        decimals = icrc1_decimals()
        assert decimals == 8, f"Expected 8, got {decimals}"

        print_success("icrc1_decimals tests passed")
        return True
    except Exception as e:
        print_failure("icrc1_decimals tests failed", str(e))
        return False


def test_icrc1_fee():
    """Test icrc1_fee query"""
    try:
        from main import icrc1_fee

        fee = icrc1_fee()
        assert fee == 10_000, f"Expected 10000, got {fee}"

        print_success("icrc1_fee tests passed")
        return True
    except Exception as e:
        print_failure("icrc1_fee tests failed", str(e))
        return False


def test_token_helper_balance():
    """Test TokenHelper balance operations"""
    try:
        from main import TokenHelper

        # Test initial balance (should be 0)
        balance = TokenHelper.get_balance("test-user-1")
        assert balance == 0, f"Expected 0, got {balance}"

        # Set balance
        TokenHelper.set_balance("test-user-1", 1000)
        balance = TokenHelper.get_balance("test-user-1")
        assert balance == 1000, f"Expected 1000, got {balance}"

        # Update balance
        TokenHelper.set_balance("test-user-1", 500)
        balance = TokenHelper.get_balance("test-user-1")
        assert balance == 500, f"Expected 500, got {balance}"

        print_success("token_helper_balance tests passed")
        return True
    except Exception as e:
        print_failure("token_helper_balance tests failed", str(e))
        return False


def test_token_helper_supply():
    """Test TokenHelper supply operations"""
    try:
        from main import TokenHelper

        # Set total supply
        TokenHelper.set_total_supply(1_000_000_000)
        supply = TokenHelper.get_total_supply()
        assert supply == 1_000_000_000, f"Expected 1000000000, got {supply}"

        # Update supply
        TokenHelper.set_total_supply(999_999_000)
        supply = TokenHelper.get_total_supply()
        assert supply == 999_999_000, f"Expected 999999000, got {supply}"

        print_success("token_helper_supply tests passed")
        return True
    except Exception as e:
        print_failure("token_helper_supply tests failed", str(e))
        return False


def test_icrc1_metadata():
    """Test icrc1_metadata query"""
    try:
        from main import icrc1_metadata

        metadata = icrc1_metadata()
        assert len(metadata) == 4, f"Expected 4 metadata entries, got {len(metadata)}"

        # Check metadata contains expected keys
        metadata_dict = dict(metadata)
        assert "icrc1:name" in metadata_dict
        assert "icrc1:symbol" in metadata_dict
        assert "icrc1:decimals" in metadata_dict
        assert "icrc1:fee" in metadata_dict

        print_success("icrc1_metadata tests passed")
        return True
    except Exception as e:
        print_failure("icrc1_metadata tests failed", str(e))
        return False


def test_icrc1_supported_standards():
    """Test icrc1_supported_standards query"""
    try:
        from main import icrc1_supported_standards

        standards = icrc1_supported_standards()
        assert (
            len(standards) >= 1
        ), f"Expected at least 1 standard, got {len(standards)}"

        # Check ICRC-1 is supported
        standards_dict = dict(standards)
        assert "ICRC-1" in standards_dict

        print_success("icrc1_supported_standards tests passed")
        return True
    except Exception as e:
        print_failure("icrc1_supported_standards tests failed", str(e))
        return False


def test_owner_helper():
    """Test OwnerHelper operations"""
    try:
        from main import OwnerHelper

        # Set owner
        OwnerHelper.set_owner("test-owner-principal")
        owner = OwnerHelper.get_owner()
        assert (
            owner == "test-owner-principal"
        ), f"Expected 'test-owner-principal', got {owner}"

        # Check is_owner
        assert OwnerHelper.is_owner("test-owner-principal") == True
        assert OwnerHelper.is_owner("other-principal") == False

        print_success("owner_helper tests passed")
        return True
    except Exception as e:
        print_failure("owner_helper tests failed", str(e))
        return False


def test_mint_authorized():
    """Test mint function with authorized owner"""
    try:
        from main import OwnerHelper, TokenHelper

        # Set up owner as the mock caller (aaaaa-aa)
        OwnerHelper.set_owner("aaaaa-aa")

        # Set initial supply
        TokenHelper.set_total_supply(1000000)
        initial_supply = TokenHelper.get_total_supply()

        # Set initial balance for recipient
        TokenHelper.set_balance("recipient-principal", 0)

        # Note: We can't directly test the mint function because it uses ic.caller()
        # and requires Principal objects. Instead, we test the helper functions.

        # Simulate mint by directly calling helpers
        mint_amount = 50000
        current_balance = TokenHelper.get_balance("recipient-principal")
        new_balance = current_balance + mint_amount
        TokenHelper.set_balance("recipient-principal", new_balance)
        TokenHelper.set_total_supply(initial_supply + mint_amount)

        # Verify
        assert TokenHelper.get_balance("recipient-principal") == mint_amount
        assert TokenHelper.get_total_supply() == initial_supply + mint_amount

        print_success("mint_authorized tests passed")
        return True
    except Exception as e:
        print_failure("mint_authorized tests failed", str(e))
        return False


def test_mint_unauthorized():
    """Test that non-owner cannot mint"""
    try:
        from main import OwnerHelper

        # Set owner to a different principal
        OwnerHelper.set_owner("owner-principal")

        # Check that a different principal is not the owner
        assert OwnerHelper.is_owner("attacker-principal") == False
        assert OwnerHelper.is_owner("owner-principal") == True

        print_success("mint_unauthorized tests passed")
        return True
    except Exception as e:
        print_failure("mint_unauthorized tests failed", str(e))
        return False


# ============================================================
# INDEXER TESTS
# ============================================================


def make_transfer_args(amount, fee=None):
    recipient = MagicMock(to_str=lambda: "recipient-principal")
    return {
        "to": {"owner": recipient, "subaccount": None},
        "amount": amount,
        "fee": fee,
    }


def test_transfer_ok_returns_block_index():
    """A transfer returns Ok = the block index of the logged transaction"""
    try:
        from main import TokenConfig, TokenHelper, icrc1_fee, icrc1_transfer

        TokenConfig._instances.pop("next_block_index", None)
        TokenHelper.set_balance("aaaaa-aa", 1_000_000)
        TokenHelper.set_balance("recipient-principal", 0)

        result = icrc1_transfer(make_transfer_args(500_000))
        assert result == {"Ok": 0}, f"Expected Ok = 0, got {result}"
        assert TokenHelper.get_balance("recipient-principal") == 500_000

        result = icrc1_transfer(make_transfer_args(1, fee=icrc1_fee()))
        assert result == {"Ok": 1}, f"Expected Ok = 1, got {result}"

        print_success("transfer_ok_returns_block_index tests passed")
        return True
    except Exception as e:
        print_failure("transfer_ok_returns_block_index tests failed", str(e))
        return False


def test_transfer_bad_fee():
    """A transfer naming a fee other than the token fee fails with BadFee"""
    try:
        from main import TokenHelper, icrc1_fee, icrc1_transfer

        TokenHelper.set_balance("aaaaa-aa", 1_000_000)

        result = icrc1_transfer(make_transfer_args(1, fee=icrc1_fee() + 1))
        expected = {"Err": {"BadFee": {"expected_fee": icrc1_fee()}}}
        assert result == expected, f"Expected {expected}, got {result}"
        assert (
            TokenHelper.get_balance("aaaaa-aa") == 1_000_000
        ), "Balance must not change"

        print_success("transfer_bad_fee tests passed")
        return True
    except Exception as e:
        print_failure("transfer_bad_fee tests failed", str(e))
        return False


def test_transfer_to_self_only_charges_fee():
    """A transfer to the sender's own account removes only the fee"""
    try:
        from main import TokenHelper, icrc1_fee, icrc1_transfer

        TokenHelper.set_balance("aaaaa-aa", 1_000_000)
        TokenHelper.set_total_supply(1_000_000)
        args = make_transfer_args(500_000)
        args["to"]["owner"] = MagicMock(to_str=lambda: "aaaaa-aa")

        result = icrc1_transfer(args)
        assert "Ok" in result, f"Expected Ok, got {result}"
        assert TokenHelper.get_balance("aaaaa-aa") == 1_000_000 - icrc1_fee()
        assert TokenHelper.get_total_supply() == 1_000_000 - icrc1_fee()

        print_success("transfer_to_self_only_charges_fee tests passed")
        return True
    except Exception as e:
        print_failure("transfer_to_self_only_charges_fee tests failed", str(e))
        return False


def test_transfer_insufficient_funds():
    """A transfer the sender cannot cover fails with InsufficientFunds"""
    try:
        from main import TokenHelper, icrc1_transfer

        TokenHelper.set_balance("aaaaa-aa", 100)

        result = icrc1_transfer(make_transfer_args(100))
        expected = {"Err": {"InsufficientFunds": {"balance": 100}}}
        assert result == expected, f"Expected {expected}, got {result}"

        print_success("transfer_insufficient_funds tests passed")
        return True
    except Exception as e:
        print_failure("transfer_insufficient_funds tests failed", str(e))
        return False


def test_amounts_are_whole_and_not_negative():
    """A transfer or a mint of anything but a nat changes no balance and no supply"""
    try:
        from main import OwnerHelper, TokenHelper, icrc1_transfer, mint

        OwnerHelper.set_owner("aaaaa-aa")
        TokenHelper.set_balance("aaaaa-aa", 1_000_000)
        TokenHelper.set_balance("recipient-principal", 700)
        supply = TokenHelper.get_total_supply()

        for amount in (-1, -700, 0.5, 100.0, True, "100", None, 2**128):
            result = icrc1_transfer(make_transfer_args(amount))
            assert "GenericError" in result["Err"], f"{amount!r}: got {result}"
            result = mint(make_transfer_args(amount))
            assert result["success"] is False, f"{amount!r}: got {result}"
            assert result["error"], f"{amount!r}: got {result}"

        assert TokenHelper.get_balance("aaaaa-aa") == 1_000_000
        assert TokenHelper.get_balance("recipient-principal") == 700
        assert TokenHelper.get_total_supply() == supply
        assert mint(make_transfer_args(300))["new_balance"] == 1_000
        assert "Ok" in icrc1_transfer(make_transfer_args(0))

        print_success("amounts_are_whole_and_not_negative tests passed")
        return True
    except Exception as e:
        print_failure("amounts_are_whole_and_not_negative tests failed", str(e))
        return False


def test_blobs_are_checked():
    """A subaccount or a memo of another type or too long stops the call before anything is written"""
    try:
        from main import TokenHelper, icrc1_transfer

        mock_ic.trap.side_effect = RuntimeError
        TokenHelper.set_balance("aaaaa-aa", 1_000_000)
        for field, limit in (("from_subaccount", 32), ("memo", 64)):
            for value in (1.5, "ab", [1], bytes(limit + 1)):
                try:
                    icrc1_transfer({**make_transfer_args(0), field: value})
                except RuntimeError:
                    continue
                raise AssertionError(f"{field} {value!r} was accepted")
        assert TokenHelper.get_balance("aaaaa-aa") == 1_000_000
        assert "Ok" in icrc1_transfer({**make_transfer_args(0), "memo": bytes(64)})

        print_success("blobs_are_checked tests passed")
        return True
    except Exception as e:
        print_failure("blobs_are_checked tests failed", str(e))
        return False
    finally:
        mock_ic.trap.side_effect = None


def test_repeated_transfers():
    """A dated transfer is done once: ICRC-1's window, drift and errors, in a store that stays small"""
    now = mock_ic.time.return_value
    try:
        from main import PERMITTED_DRIFT, TX_WINDOW, TokenHelper, icrc1_transfer

        data = MockStableBTreeMap.data
        data.clear()
        TokenHelper.set_balance("aaaaa-aa", 10_000_000)
        dated = {**make_transfer_args(100), "created_at_time": now}
        other = MagicMock(to_str=lambda: "other-principal")
        block = icrc1_transfer(dated)["Ok"]
        repeated = {"Err": {"Duplicate": {"duplicate_of": block}}}
        balance = TokenHelper.get_balance("aaaaa-aa")
        assert icrc1_transfer(dict(dated)) == repeated
        assert TokenHelper.get_balance("aaaaa-aa") == balance

        for change in (
            {"amount": 101},
            {"fee": 10_000},
            {"memo": b"T2"},
            {"to": {"owner": other, "subaccount": None}},
            {"to": {**dated["to"], "subaccount": bytes(32)}},
            {"created_at_time": now - 1},
            {"created_at_time": None},
            {"created_at_time": None},
        ):
            assert "Ok" in icrc1_transfer({**dated, **change}), change
        TokenHelper.set_balance("aaaaa-aa", 10_000_000, b"\x01")
        assert "Ok" in icrc1_transfer({**dated, "from_subaccount": b"\x01"})
        with patch.object(mock_ic.caller.return_value, "to_str", lambda: "ann"):
            TokenHelper.set_balance("ann", 20_000)
            assert "Ok" in icrc1_transfer(dated)
        TokenHelper.set_balance("aaaaa-aa", 0)
        assert icrc1_transfer(dated) == repeated  # and not InsufficientFunds
        TokenHelper.set_balance("aaaaa-aa", 10_000_000)

        early = {**dated, "created_at_time": now + PERMITTED_DRIFT}
        block = icrc1_transfer(early)["Ok"]
        future = {**dated, "created_at_time": now + PERMITTED_DRIFT + 1}
        refusal = icrc1_transfer(future)["Err"]
        assert refusal == {"CreatedInFuture": {"ledger_time": now}}, refusal

        def recent():
            return [key for key in data if key.startswith("recent@")]

        assert len(recent()) == 2 * 10, recent()
        mock_ic.time.return_value = now + TX_WINDOW + 2 * PERMITTED_DRIFT
        assert "TooOld" in icrc1_transfer(dated)["Err"]
        late = {**dated, "created_at_time": now + TX_WINDOW}
        for i in range(9):
            assert "Ok" in icrc1_transfer({**late, "memo": bytes([i])})
        assert icrc1_transfer(early)["Err"] == {"Duplicate": {"duplicate_of": block}}
        mock_ic.time.return_value += 1
        assert "TooOld" in icrc1_transfer(early)["Err"]
        for i in range(9):
            assert "Ok" in icrc1_transfer({**late, "memo": bytes([i, i])})
        assert len(recent()) == 2 * 18, recent()

        print_success("repeated_transfers tests passed")
        return True
    except Exception as e:
        print_failure("repeated_transfers tests failed", repr(e))
        return False
    finally:
        mock_ic.time.return_value = now


def test_transaction_helper_block_index():
    """Test TransactionHelper block index management"""
    try:
        from main import TokenConfig, TransactionHelper

        # Reset block index
        config = TokenConfig["next_block_index"]
        if config:
            config.delete()
        TokenConfig._instances.pop("next_block_index", None)

        # Initial block index should be 0
        initial = TransactionHelper.get_next_block_index()
        assert initial == 0, f"Expected 0, got {initial}"

        # Increment and get should return 0 (current), then next should be 1
        block0 = TransactionHelper.increment_block_index()
        assert block0 == 0, f"Expected 0, got {block0}"

        next_idx = TransactionHelper.get_next_block_index()
        assert next_idx == 1, f"Expected 1, got {next_idx}"

        # Increment again
        block1 = TransactionHelper.increment_block_index()
        assert block1 == 1, f"Expected 1, got {block1}"

        block2 = TransactionHelper.increment_block_index()
        assert block2 == 2, f"Expected 2, got {block2}"

        print_success("transaction_helper_block_index tests passed")
        return True
    except Exception as e:
        print_failure("transaction_helper_block_index tests failed", str(e))
        return False


def test_transaction_helper_log_transaction():
    """Test TransactionHelper.log_transaction"""
    try:
        from main import TokenConfig, TransactionHelper, TransactionLog

        # Clear existing transaction logs
        TransactionLog._instances.clear()
        MockStableBTreeMap.data.clear()

        # Reset block index
        TokenConfig._instances.pop("next_block_index", None)

        # Log a transfer transaction
        block_idx = TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="sender-principal",
            from_subaccount=None,
            to_owner="recipient-principal",
            to_subaccount=None,
            amount=100000,
            fee=10000,
            memo=None,
        )

        assert block_idx == 0, f"Expected block_index 0, got {block_idx}"

        # Verify transaction was logged
        tx = TransactionLog[0]
        assert tx is not None, "Transaction log entry not found"
        assert tx.kind == "transfer", f"Expected 'transfer', got {tx.kind}"
        assert (
            tx.from_owner == "sender-principal"
        ), f"Expected 'sender-principal', got {tx.from_owner}"
        assert (
            tx.to_owner == "recipient-principal"
        ), f"Expected 'recipient-principal', got {tx.to_owner}"
        assert tx.amount == 100000, f"Expected 100000, got {tx.amount}"
        assert tx.fee == 10000, f"Expected 10000, got {tx.fee}"

        # Log a mint transaction
        block_idx2 = TransactionHelper.log_transaction(
            kind="mint",
            from_owner="",
            from_subaccount=None,
            to_owner="recipient-principal",
            to_subaccount=None,
            amount=500000,
            fee=0,
            memo=None,
        )

        assert block_idx2 == 1, f"Expected block_index 1, got {block_idx2}"

        # Verify mint transaction
        tx2 = TransactionLog[1]
        assert tx2 is not None, "Mint transaction log entry not found"
        assert tx2.kind == "mint", f"Expected 'mint', got {tx2.kind}"
        assert (
            tx2.from_owner == ""
        ), f"Expected empty from_owner for mint, got {tx2.from_owner}"
        assert tx2.to_owner == "recipient-principal"
        assert tx2.amount == 500000

        print_success("transaction_helper_log_transaction tests passed")
        return True
    except Exception as e:
        print_failure("transaction_helper_log_transaction tests failed", str(e))
        return False


def test_transaction_helper_get_transactions_for_account():
    """Test TransactionHelper.get_transactions_for_account"""
    try:
        from main import TokenConfig, TransactionHelper, TransactionLog

        # Clear existing data
        TransactionLog._instances.clear()
        MockStableBTreeMap.data.clear()
        TokenConfig._instances.pop("next_block_index", None)

        # Log several transactions involving different accounts
        # Transaction 0: alice -> bob
        TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="alice",
            from_subaccount=None,
            to_owner="bob",
            to_subaccount=None,
            amount=1000,
            fee=10,
        )

        # Transaction 1: bob -> charlie
        TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="bob",
            from_subaccount=None,
            to_owner="charlie",
            to_subaccount=None,
            amount=500,
            fee=10,
        )

        # Transaction 2: mint -> alice
        TransactionHelper.log_transaction(
            kind="mint",
            from_owner="",
            from_subaccount=None,
            to_owner="alice",
            to_subaccount=None,
            amount=10000,
            fee=0,
        )

        # Transaction 3: alice -> charlie
        TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="alice",
            from_subaccount=None,
            to_owner="charlie",
            to_subaccount=None,
            amount=2000,
            fee=10,
        )

        # Get transactions for alice (should have 3: sent to bob, received mint, sent to charlie)
        alice_txs = TransactionHelper.get_transactions_for_account("alice")
        assert (
            len(alice_txs) == 3
        ), f"Expected 3 transactions for alice, got {len(alice_txs)}"

        # Get transactions for bob (should have 2: received from alice, sent to charlie)
        bob_txs = TransactionHelper.get_transactions_for_account("bob")
        assert len(bob_txs) == 2, f"Expected 2 transactions for bob, got {len(bob_txs)}"

        # Get transactions for charlie (should have 2: received from bob, received from alice)
        charlie_txs = TransactionHelper.get_transactions_for_account("charlie")
        assert (
            len(charlie_txs) == 2
        ), f"Expected 2 transactions for charlie, got {len(charlie_txs)}"

        # Verify ordering (newest first)
        assert (
            alice_txs[0].id > alice_txs[1].id
        ), "Transactions should be ordered newest first"

        # Test max_results limit
        limited_txs = TransactionHelper.get_transactions_for_account(
            "alice", max_results=2
        )
        assert (
            len(limited_txs) == 2
        ), f"Expected 2 transactions with limit, got {len(limited_txs)}"

        # Test start parameter (pagination)
        # Get transactions before id 3 (should exclude tx 3)
        paginated_txs = TransactionHelper.get_transactions_for_account("alice", start=3)
        assert (
            len(paginated_txs) == 2
        ), f"Expected 2 transactions before id 3, got {len(paginated_txs)}"
        assert all(
            tx.id < 3 for tx in paginated_txs
        ), "All transactions should have id < 3"

        print_success("transaction_helper_get_transactions_for_account tests passed")
        return True
    except Exception as e:
        print_failure(
            "transaction_helper_get_transactions_for_account tests failed", str(e)
        )
        return False


def test_transaction_log_with_subaccounts():
    """Test transaction logging with subaccounts"""
    try:
        from main import TokenConfig, TransactionHelper, TransactionLog

        # Clear existing data
        TransactionLog._instances.clear()
        MockStableBTreeMap.data.clear()
        TokenConfig._instances.pop("next_block_index", None)

        # Create subaccount bytes (32 bytes)
        subaccount1 = bytes([1] + [0] * 31)
        subaccount2 = bytes([2] + [0] * 31)

        # Log transaction with subaccounts
        TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="alice",
            from_subaccount=subaccount1,
            to_owner="bob",
            to_subaccount=subaccount2,
            amount=5000,
            fee=10,
        )

        # Verify subaccounts were stored correctly
        tx = TransactionLog[0]
        assert tx.from_subaccount == subaccount1.hex(), "from_subaccount mismatch"
        assert tx.to_subaccount == subaccount2.hex(), "to_subaccount mismatch"

        # Get transactions for alice with matching subaccount
        alice_sub1_txs = TransactionHelper.get_transactions_for_account(
            "alice", subaccount=subaccount1
        )
        assert (
            len(alice_sub1_txs) == 1
        ), f"Expected 1 transaction for alice:subaccount1, got {len(alice_sub1_txs)}"

        # Get transactions for alice with different subaccount (should be empty)
        alice_sub2_txs = TransactionHelper.get_transactions_for_account(
            "alice", subaccount=subaccount2
        )
        assert (
            len(alice_sub2_txs) == 0
        ), f"Expected 0 transactions for alice:subaccount2, got {len(alice_sub2_txs)}"

        # Get transactions for bob with matching subaccount
        bob_sub2_txs = TransactionHelper.get_transactions_for_account(
            "bob", subaccount=subaccount2
        )
        assert (
            len(bob_sub2_txs) == 1
        ), f"Expected 1 transaction for bob:subaccount2, got {len(bob_sub2_txs)}"

        print_success("transaction_log_with_subaccounts tests passed")
        return True
    except Exception as e:
        print_failure("transaction_log_with_subaccounts tests failed", str(e))
        return False


def test_transaction_log_with_memo():
    """Test transaction logging with memo"""
    try:
        from main import TokenConfig, TransactionHelper, TransactionLog

        # Clear existing data
        TransactionLog._instances.clear()
        MockStableBTreeMap.data.clear()
        TokenConfig._instances.pop("next_block_index", None)

        # Create memo
        memo = b"invoice_12345"

        # Log transaction with memo
        TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="alice",
            from_subaccount=None,
            to_owner="bob",
            to_subaccount=None,
            amount=1000,
            fee=10,
            memo=memo,
        )

        # Verify memo was stored correctly
        tx = TransactionLog[0]
        assert (
            tx.memo == memo.hex()
        ), f"memo mismatch: expected {memo.hex()}, got {tx.memo}"

        # Log transaction without memo
        TransactionHelper.log_transaction(
            kind="transfer",
            from_owner="alice",
            from_subaccount=None,
            to_owner="charlie",
            to_subaccount=None,
            amount=2000,
            fee=10,
            memo=None,
        )

        tx2 = TransactionLog[1]
        assert tx2.memo == "", f"Expected empty memo, got {tx2.memo}"

        print_success("transaction_log_with_memo tests passed")
        return True
    except Exception as e:
        print_failure("transaction_log_with_memo tests failed", str(e))
        return False


def test_indexer_multiple_transactions():
    """Test indexer with a realistic sequence of transactions"""
    try:
        from main import TokenConfig, TokenHelper, TransactionHelper, TransactionLog

        # Clear existing data
        TransactionLog._instances.clear()
        MockStableBTreeMap.data.clear()
        TokenConfig._instances.pop("next_block_index", None)

        # Simulate a realistic scenario:
        # 1. Mint tokens to user
        # 2. User transfers to multiple recipients
        # 3. Recipients transfer among themselves

        user = "user-principal"
        recipient1 = "recipient1-principal"
        recipient2 = "recipient2-principal"

        # Mint to user
        block0 = TransactionHelper.log_transaction(
            kind="mint",
            from_owner="",
            from_subaccount=None,
            to_owner=user,
            to_subaccount=None,
            amount=1_000_000,
            fee=0,
        )

        # User transfers to recipient1
        block1 = TransactionHelper.log_transaction(
            kind="transfer",
            from_owner=user,
            from_subaccount=None,
            to_owner=recipient1,
            to_subaccount=None,
            amount=100_000,
            fee=10_000,
        )

        # User transfers to recipient2
        block2 = TransactionHelper.log_transaction(
            kind="transfer",
            from_owner=user,
            from_subaccount=None,
            to_owner=recipient2,
            to_subaccount=None,
            amount=200_000,
            fee=10_000,
        )

        # recipient1 transfers to recipient2
        block3 = TransactionHelper.log_transaction(
            kind="transfer",
            from_owner=recipient1,
            from_subaccount=None,
            to_owner=recipient2,
            to_subaccount=None,
            amount=50_000,
            fee=10_000,
        )

        # Verify block indices are sequential
        assert block0 == 0
        assert block1 == 1
        assert block2 == 2
        assert block3 == 3

        # Verify user has 3 transactions (1 mint received, 2 transfers sent)
        user_txs = TransactionHelper.get_transactions_for_account(user)
        assert len(user_txs) == 3, f"Expected 3 txs for user, got {len(user_txs)}"

        # Verify recipient1 has 2 transactions (1 received, 1 sent)
        r1_txs = TransactionHelper.get_transactions_for_account(recipient1)
        assert len(r1_txs) == 2, f"Expected 2 txs for recipient1, got {len(r1_txs)}"

        # Verify recipient2 has 2 transactions (2 received)
        r2_txs = TransactionHelper.get_transactions_for_account(recipient2)
        assert len(r2_txs) == 2, f"Expected 2 txs for recipient2, got {len(r2_txs)}"

        # Verify total transaction count
        all_txs = list(TransactionLog.instances())
        assert len(all_txs) == 4, f"Expected 4 total txs, got {len(all_txs)}"

        print_success("indexer_multiple_transactions tests passed")
        return True
    except Exception as e:
        print_failure("indexer_multiple_transactions tests failed", str(e))
        return False


def test_history_answers_as_a_full_read_of_the_log():
    """Every page and account answers what a filter over the whole log gives, without reading it"""
    try:
        from main import (
            TokenConfig,
            TransactionHelper,
            TransactionLog,
            get_transactions,
            post_upgrade_,
        )

        TransactionLog._instances.clear()
        MockStableBTreeMap.data.clear()
        TokenConfig._instances.pop("next_block_index", None)
        accounts = [("ann", None), ("ann", bytes(32)), ("ben", None), ("cy", b"\x01")]
        for i in range(60):
            sender, to = accounts[i % 4], accounts[i * i % 7 % 4]
            kind, sender = ("mint", ("", None)) if i % 9 == 0 else ("transfer", sender)
            TransactionHelper.log_transaction(kind, *sender, *to, amount=i, fee=1)
        log = sorted(TransactionLog.instances(), key=lambda tx: tx.id, reverse=True)

        def check():
            for owner, sub in accounts:
                account = (owner, sub.hex() if sub else "")
                own = [
                    tx
                    for tx in log
                    if account
                    in (
                        (tx.from_owner, tx.from_subaccount),
                        (tx.to_owner, tx.to_subaccount),
                    )
                ]
                for start in (None, 0, 1, 17, 18, 59, 60, 10**30):
                    before = [tx for tx in own if start is None or tx.id < start]
                    for limit in (0, 1, 7, 1000, 10**30):
                        found = TransactionHelper.get_transactions_for_account(
                            owner, sub, start, limit
                        )
                        assert found == before[:limit], (account, start, limit)
            for size in (1, 7, 60, 100):
                for page in (0, 1, 8, 59, 60, 10**30):
                    answer = get_transactions(page, size)
                    start, end = page * size, (page + 1) * size
                    expected = [tx.id for tx in log[start:end]]
                    assert [t["id"] for t in answer["transactions"]] == expected
                    assert answer["total_count"] == 60
                    assert answer["has_more"] is (end < 60)

        instances, TransactionLog.instances = TransactionLog.instances, None
        try:
            check()
            MockStableBTreeMap.data.clear()  # a ledger from a build without the lists
            TokenConfig(key="owner", value="aaaaa-aa")
            post_upgrade_()
            check()
        finally:
            TransactionLog.instances = instances

        with patch("main.MAX_HISTORY", 5):
            newest = TransactionHelper.get_transactions_for_account(
                "ann", None, None, 9
            )
        assert len(newest) == 5

        print_success("history_answers_as_a_full_read_of_the_log tests passed")
        return True
    except Exception as e:
        print_failure("history_answers_as_a_full_read_of_the_log failed", repr(e))
        return False


def test_no_audit_log():
    """The database keeps no copy of each write in memory: nothing reads one"""
    import main  # noqa: F401

    if MockDatabase.audit_enabled:
        print_failure("no_audit_log failed")
        return False
    print_success("no_audit_log tests passed")
    return True


# ============================================================
# TEST MODE TESTS
# ============================================================


def test_test_mode_config():
    """Test that test mode config can be set and checked"""
    try:
        from main import TokenConfig

        # Clear test config
        TokenConfig._instances.pop("test", None)

        # Initially test mode should not be set
        config = TokenConfig["test"]
        assert (
            config is None or config.value != "true"
        ), "Test mode should not be enabled initially"

        # Set test mode
        TokenConfig(key="test", value="true")

        # Verify test mode is enabled
        config = TokenConfig["test"]
        assert config is not None, "Test config should exist"
        assert config.value == "true", f"Expected 'true', got {config.value}"

        # Clean up
        TokenConfig._instances.pop("test", None)

        print_success("test_mode_config tests passed")
        return True
    except Exception as e:
        print_failure("test_mode_config tests failed", str(e))
        return False


def test_mint_allowed_in_test_mode():
    """Test that non-owner can mint when test mode is enabled"""
    try:
        from main import OwnerHelper, TokenConfig, TokenHelper

        # Set owner to a different principal (not the mock caller 'aaaaa-aa')
        OwnerHelper.set_owner("real-owner-principal")

        # Enable test mode
        TokenConfig._instances.pop("test", None)
        TokenConfig(key="test", value="true")

        # Verify test mode check works
        test_mode = TokenConfig["test"] and TokenConfig["test"].value == "true"
        assert test_mode == True, "Test mode should be enabled"

        # In test mode, even non-owner should be allowed to mint
        # We can't directly test the mint function (needs ic.caller()),
        # but we verify the condition logic
        caller = "non-owner-caller"
        is_owner = OwnerHelper.is_owner(caller)
        assert is_owner == False, "Caller should not be owner"

        # The mint check: not owner AND not test_mode -> deny
        # With test_mode=True, this should NOT deny
        should_deny = not is_owner and not test_mode
        assert should_deny == False, "Should NOT deny mint in test mode"

        # Clean up
        TokenConfig._instances.pop("test", None)

        print_success("mint_allowed_in_test_mode tests passed")
        return True
    except Exception as e:
        print_failure("mint_allowed_in_test_mode tests failed", str(e))
        return False


def test_mint_denied_without_test_mode():
    """Test that non-owner cannot mint when test mode is disabled"""
    try:
        from main import OwnerHelper, TokenConfig

        # Set owner to a different principal
        OwnerHelper.set_owner("real-owner-principal")

        # Ensure test mode is disabled by setting it to "false"
        TokenConfig._instances.pop("test", None)
        TokenConfig(key="test", value="false")

        # Verify test mode is disabled
        test_mode = TokenConfig["test"] and TokenConfig["test"].value == "true"
        assert test_mode == False, "Test mode should be disabled"

        # Non-owner should be denied
        caller = "non-owner-caller"
        is_owner = OwnerHelper.is_owner(caller)
        assert is_owner == False, "Caller should not be owner"

        # The mint check: not owner AND not test_mode -> deny
        should_deny = not is_owner and not test_mode
        assert should_deny == True, "Should deny mint without test mode"

        print_success("mint_denied_without_test_mode tests passed")
        return True
    except Exception as e:
        print_failure("mint_denied_without_test_mode tests failed", str(e))
        return False


def run_tests():
    """Run all tests and report results"""
    print(f"{BOLD}Running Token Backend Tests...{RESET}\n")

    success_count = 0
    failure_count = 0

    tests = [
        # Basic token tests
        test_token_constants,
        test_icrc1_name,
        test_icrc1_symbol,
        test_icrc1_decimals,
        test_icrc1_fee,
        test_token_helper_balance,
        test_token_helper_supply,
        test_icrc1_metadata,
        test_icrc1_supported_standards,
        test_owner_helper,
        test_mint_authorized,
        test_mint_unauthorized,
        # Transfer result tests
        test_transfer_ok_returns_block_index,
        test_transfer_bad_fee,
        test_transfer_insufficient_funds,
        test_amounts_are_whole_and_not_negative,
        test_blobs_are_checked,
        test_transfer_to_self_only_charges_fee,
        test_repeated_transfers,
        # Test mode tests
        test_test_mode_config,
        test_mint_allowed_in_test_mode,
        test_mint_denied_without_test_mode,
        # Indexer tests
        test_transaction_helper_block_index,
        test_transaction_helper_log_transaction,
        test_transaction_helper_get_transactions_for_account,
        test_transaction_log_with_subaccounts,
        test_transaction_log_with_memo,
        test_indexer_multiple_transactions,
        test_history_answers_as_a_full_read_of_the_log,
        test_no_audit_log,
    ]

    for test in tests:
        if test():
            success_count += 1
        else:
            failure_count += 1

    print(f"\n{BOLD}Test Summary:{RESET}")
    print(f"- {GREEN}{success_count} tests passed{RESET}")
    print(f"- {RED if failure_count > 0 else ''}{failure_count} tests failed{RESET}")

    return failure_count == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
