"""An upgrade to the wasm under test keeps everything a ledger holds.

Each starting build is installed on PocketIC with the init argument staging's ledger was
installed with, then seeded: transfers between three accounts (with fee and memo, one to a
subaccount) and a mint. Everything is read as stored, the canister is upgraded to the wasm
under test, read again and compared value by value. Then an old balance is spent.

An upgrade may also be refused (the canister traps in post_upgrade, so the IC keeps the old
module and memory): that loses nothing. The builds live ledgers run must upgrade.

None of these builds implements ICRC-2, so there is no approve or transfer_from to seed.

    TOKEN_WASM=<the wasm under test> POCKET_IC_BIN=<pocket-ic server> pytest token/tests/upgrade

The released wasms are downloaded and checked against their module hashes.
"""

import base64
import gzip
import hashlib
import os
import urllib.request
from pathlib import Path

import pytest
from ic.candid import Types, decode, encode, labelHash
from ic.principal import Principal
from pocket_ic import PocketIC

TOKEN_DIR = Path(__file__).resolve().parents[2]
TOKEN_WASM = Path(
    os.environ.get(
        "TOKEN_WASM", TOKEN_DIR / ".basilisk/token_backend/token_backend.wasm"
    )
)
RELEASES = "https://github.com/smart-social-contracts"

# name: (url, sha256 of the module, the builds a live ledger runs must upgrade)
STARTING_BUILDS = {
    # Staging's ledger 3k3jj and production's cv35p run this build, and realms-gos
    # v0.7.0 ships it as token-backend-v0.7.0.wasm.gz. Basilisk 0.11: ic-stable-structures.
    "ic-tokens-v0.1.0": (
        f"{RELEASES}/ic-tokens/releases/download/v0.1.0/token_backend.wasm.gz",
        "a1734ad2ec260ce85e541f860dbcaf8c846423709177587c7e5f70adc47e461a",
        True,
    ),
    # Basilisk 0.10: maps serialised to stable memory as JSON in pre_upgrade.
    "ic-python-token-v0.5.2": (
        f"{RELEASES}/ic-python-token/releases/download/v0.5.2/token_backend.wasm.gz",
        "2b9f25950657f559e2e6a203d1cd8971e4a9881a1959007d202e145d7358e192",
        False,
    ),
    "ic-python-token-v0.6.0": (
        f"{RELEASES}/ic-python-token/releases/download/v0.6.0/token_backend.wasm.gz",
        "4944db4ed1b5670e51912a1fff71a46f905a60da4faede10ac6cf47e33e10950",
        False,
    ),
    # The wasm under test, upgraded to itself.
    "this-build": (None, None, True),
}

# Staging's install_arg for token-backend (realms-gos casals.staging.json).
INIT = {
    "name": "Realms Token",
    "symbol": "REALMS",
    "decimals": 8,
    "total_supply": 100_000_000_000_000_000,
    "fee": 10_000,
    "test": [False],
}
FEE = 10_000
# What the token's post_upgrade traps with when it finds no ledger to keep.
REFUSAL = "no ledger in stable memory"

CREATOR = Principal.from_str("zqhbv-iaaaa-aaaau-ahewq-cai")  # staging's conductor
ALICE = Principal.self_authenticating(b"alice")
BOB = Principal.self_authenticating(b"bob")
BOB_SAVINGS = bytes(31) + b"\x01"

INIT_ARGS = Types.Record(
    {
        "name": Types.Text,
        "symbol": Types.Text,
        "decimals": Types.Nat8,
        "total_supply": Types.Nat,
        "fee": Types.Nat,
        "test": Types.Opt(Types.Bool),
    }
)
ACCOUNT = Types.Record(
    {"owner": Types.Principal, "subaccount": Types.Opt(Types.Vec(Types.Nat8))}
)
TRANSFER_ARGS = Types.Record(
    {
        "from_subaccount": Types.Opt(Types.Vec(Types.Nat8)),
        "to": ACCOUNT,
        "amount": Types.Nat,
        "fee": Types.Opt(Types.Nat),
        "memo": Types.Opt(Types.Vec(Types.Nat8)),
        "created_at_time": Types.Opt(Types.Nat64),
    }
)
MINT_ARGS = Types.Record({"to": ACCOUNT, "amount": Types.Nat})
HISTORY_ARGS = Types.Record(
    {"account": ACCOUNT, "start": Types.Opt(Types.Nat), "max_results": Types.Nat}
)
_INSTALL = Types.Record(
    {
        "mode": Types.Variant({"install": Types.Null, "upgrade": Types.Null}),
        "canister_id": Types.Principal,
        "wasm_module": Types.Vec(Types.Nat8),
        "arg": Types.Vec(Types.Nat8),
    }
)

# Field names of the replies, to show a difference by name rather than by candid hash.
FIELDS = {
    labelHash(name): name
    for name in (
        "Ok Err BadFee InsufficientFunds GenericError expected_fee balance message"
        " error_code success block_index error new_balance owner subaccount id kind"
        " timestamp from_owner from_subaccount to_owner to_subaccount amount fee memo"
        " transactions total_count page page_size has_more from_address to_address"
        " holders total_supply holder_count address transaction oldest_tx_id transfer"
        " mint burn approve to from spender created_at_time Duplicate duplicate_of"
        " TooOld CreatedInFuture ledger_time"
    ).split()
}


def _named(value):
    if isinstance(value, dict):
        return {
            FIELDS.get(int(k.lstrip("_")), k) if k.startswith("_") else k: _named(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_named(v) for v in value]
    return value.to_str() if isinstance(value, Principal) else value


def _reply(raw):
    return [_named(v["value"]) for v in decode(raw)]


def _account(owner, subaccount=None):
    return {
        "owner": owner.to_str(),
        "subaccount": [list(subaccount)] if subaccount else [],
    }


def _gzipped(wasm):
    """The wasm gzipped, as the IC takes it: a module is larger than one ingress message."""
    return wasm if wasm[:2] == b"\x1f\x8b" else gzip.compress(wasm)


def _released_wasm(name, url, sha256, cache):
    path = cache / f"{name}.wasm.gz"
    if not path.exists():
        urllib.request.urlretrieve(url, path)
    wasm = path.read_bytes()
    assert (
        hashlib.sha256(gzip.decompress(wasm)).hexdigest() == sha256
    ), f"{url} is not the module {sha256[:8]}"
    return wasm


@pytest.fixture(scope="module")
def wasm_under_test():
    assert (
        TOKEN_WASM.exists()
    ), f"no wasm under test at {TOKEN_WASM}: build it or set TOKEN_WASM"
    return _gzipped(TOKEN_WASM.read_bytes())


@pytest.fixture(scope="module")
def pic():
    return PocketIC()


class Ledger:
    """One token canister on PocketIC, controlled and created by CREATOR."""

    def __init__(self, pic, wasm):
        self.pic = pic
        pic.set_sender(CREATOR)
        self.id = pic.create_canister(
            settings={
                "controllers": [[CREATOR.bytes]],
                "compute_allocation": [],
                "memory_allocation": [],
                "freezing_threshold": [],
            }
        )
        pic.add_cycles(self.id, 10**15)
        self._install_code(
            "install", wasm, encode([{"type": INIT_ARGS, "value": INIT}])
        )

    def _install_code(self, mode, wasm, arg):
        self.pic.set_sender(CREATOR)
        payload = {
            "mode": {mode: None},
            "canister_id": self.id.bytes,
            "wasm_module": wasm,
            "arg": arg,
        }
        self.pic.update_call_with_effective_principal(
            None,
            {"CanisterId": base64.b64encode(self.id.bytes).decode()},
            "install_code",
            encode([{"type": _INSTALL, "value": payload}]),
        )

    def upgrade(self, wasm):
        """True if the canister now runs ``wasm``, False if its post_upgrade refused it."""
        for _ in range(10):
            try:
                self._install_code("upgrade", wasm, encode([]))
                return True
            except ValueError as error:  # PocketIC reports a reject as a ValueError
                if REFUSAL in str(error):
                    print(f"upgrade refused: {str(error)[:300]}")
                    return False
                if "CanisterInstallCodeRateLimited" not in str(error):
                    raise
                # The IC rate-limits install_code after an expensive install: let rounds pass.
                for _ in range(10):
                    self.pic.tick()
        raise AssertionError("install_code stayed rate-limited")

    def query(self, method, *args):
        return _reply(self.pic.query_call(self.id, method, encode(list(args))))

    def update(self, sender, method, *args):
        self.pic.set_sender(sender)
        return _reply(self.pic.update_call(self.id, method, encode(list(args))))

    def transfer(self, sender, to, amount, memo, to_subaccount=None):
        args = {
            "from_subaccount": [],
            "to": _account(to, to_subaccount),
            "amount": amount,
            "fee": [FEE],
            "memo": [list(memo)],
            "created_at_time": [],
        }
        (result,) = self.update(
            sender, "icrc1_transfer", {"type": TRANSFER_ARGS, "value": args}
        )
        # v0.6.0 answers the ICRC-1 variant; ic-tokens v0.1.0 and v0.5.2 a record.
        assert (
            "Ok" in result or result.get("success") is True
        ), f"transfer refused: {result}"

    def balance(self, owner, subaccount=None):
        return self.query(
            "icrc1_balance_of", {"type": ACCOUNT, "value": _account(owner, subaccount)}
        )[0]

    def history(self, owner, subaccount, start):
        args = {
            "account": _account(owner, subaccount),
            "start": start,
            "max_results": 10,
        }
        (answer,) = self.query(
            "get_account_transactions", {"type": HISTORY_ARGS, "value": args}
        )
        return answer["Ok"]

    def stored(self):
        """Everything the ledger answers about what it stores."""
        nat = lambda n: {"type": Types.Nat, "value": n}  # noqa: E731
        accounts = [(CREATOR, None), (ALICE, None), (BOB, None), (BOB, BOB_SAVINGS)]
        (page,) = self.query("get_transactions", nat(0), nat(100))
        state = {
            method: self.query(method)
            for method in (
                "icrc1_name",
                "icrc1_symbol",
                "icrc1_decimals",
                "icrc1_fee",
                "icrc1_total_supply",
                "icrc1_minting_account",
                "icrc1_metadata",
                "get_owner",
                "is_test_mode",
                "get_token_distribution",
            )
        }
        state["balances"] = {
            f"{o.to_str()}:{(s or b'').hex()}": self.balance(o, s) for o, s in accounts
        }
        state["histories"] = {
            f"{o.to_str()}:{(s or b'').hex()} {start}": self.history(o, s, start)
            for o, s in accounts
            for start in ([], [2])
        }
        state["transactions"] = page
        # By the block's own number: builds before 0.8.1 answered block n with block n - 1.
        found = [
            self.query("get_transaction", nat(i))[0]
            for i in range(page["total_count"] + 1)
        ]
        state["transaction details"] = {row[0]["id"]: row[0] for row in found if row}
        assert len(state["transaction details"]) == page["total_count"]
        return state


def test_a_repeated_transfer_is_recognised_across_an_upgrade(pic, wasm_under_test):
    ledger = Ledger(pic, wasm_under_test)
    now = pic.get_time()["nanos_since_epoch"]
    args = {
        "from_subaccount": [],
        "to": _account(ALICE),
        "amount": 700,
        "fee": [],
        "memo": [list(b"T1")],
        "created_at_time": [now],
    }

    def send(created_at_time):
        value = {**args, "created_at_time": [created_at_time]}
        call = {"type": TRANSFER_ARGS, "value": value}
        return ledger.update(CREATOR, "icrc1_transfer", call)[0]

    assert send(now) == {"Ok": 0}
    assert send(now + 1) == {"Ok": 1}
    assert ledger.upgrade(wasm_under_test)
    assert send(now) == {"Err": {"Duplicate": {"duplicate_of": 0}}}
    assert ledger.balance(ALICE) == 1_400
    assert send(now + 10 * 60 * 10**9)["Err"]["CreatedInFuture"]["ledger_time"] >= now
    pic.advance_time(25 * 3600 * 10**9)
    assert send(now) == {"Err": {"TooOld": None}}


def _differences(before, after, path=""):
    if isinstance(before, dict) and isinstance(after, dict):
        return [
            d
            for key in sorted(set(before) | set(after), key=str)
            for d in _differences(before.get(key), after.get(key), f"{path}/{key}")
        ]
    if (
        isinstance(before, list)
        and isinstance(after, list)
        and len(before) == len(after)
    ):
        return [
            d
            for i, (b, a) in enumerate(zip(before, after))
            for d in _differences(b, a, f"{path}[{i}]")
        ]
    return [] if before == after else [f"{path}: {before!r} -> {after!r}"]


def _seed(ledger):
    ledger.transfer(CREATOR, ALICE, 5_000_000_000, b"seed: creator to alice")
    ledger.transfer(ALICE, BOB, 1_000_000_000, b"seed: alice to bob")
    ledger.transfer(
        CREATOR, BOB, 250_000_000, b"seed: creator to bob's savings", BOB_SAVINGS
    )
    mint = {"to": _account(BOB), "amount": 7_000}
    (minted,) = ledger.update(CREATOR, "mint", {"type": MINT_ARGS, "value": mint})
    assert minted["success"] is True, minted


@pytest.mark.parametrize("start", STARTING_BUILDS)
def test_upgrade_keeps_the_ledger(start, pic, wasm_under_test, tmp_path_factory):
    url, sha256, must_upgrade = STARTING_BUILDS[start]
    cache = Path(os.environ.get("UPGRADE_TEST_CACHE") or tmp_path_factory.getbasetemp())
    old = _released_wasm(start, url, sha256, cache) if url else wasm_under_test

    ledger = Ledger(pic, old)
    _seed(ledger)
    before = ledger.stored()
    assert before["transactions"]["total_count"] == 4, before["transactions"]
    assert sum(before["balances"].values()) == INIT["total_supply"] + 7_000 - 3 * FEE

    upgraded = ledger.upgrade(wasm_under_test)
    after = ledger.stored()

    differences = _differences(before, after)
    assert (
        not differences
    ), f"{start}: the upgrade changed what the ledger holds:\n" + "\n".join(differences)
    assert (
        upgraded or not must_upgrade
    ), f"{start}: a live ledger runs this build and must upgrade"
    print(f"{start}: {'upgraded' if upgraded else 'upgrade refused'}; every read equal")

    # Spend an old balance.
    alice = before["balances"][f"{ALICE.to_str()}:"]
    ledger.transfer(ALICE, BOB, 100_000, b"after the upgrade")
    assert ledger.balance(ALICE) == alice - 100_000 - FEE
    assert (
        ledger.query("icrc1_total_supply")[0] == before["icrc1_total_supply"][0] - FEE
    )
