from hashlib import sha256

from basilisk import (
    Opt,
    Principal,
    Record,
    StableBTreeMap,
    Tuple,
    Variant,
    Vec,
    blob,
    ic,
    init,
    nat,
    nat8,
    nat64,
    null,
    post_upgrade,
    query,
    text,
    update,
    void,
)
from ic_python_db import Database, Entity, Integer, String
from ic_python_logging import get_logger

# Initialize stable storage for the database
storage = StableBTreeMap[str, str](
    memory_id=1, max_key_size=200, max_value_size=100_000
)
Database.init(db_storage=storage)

logger = get_logger("token")


# Database Entity for storing balances
class TokenBalance(Entity):
    __alias__ = "id"
    id = String()
    amount = Integer()


# Database Entity for storing token metadata
class TokenConfig(Entity):
    __alias__ = "key"
    key = String()
    value = String()


# Database Entity for transaction log (for indexer functionality)
class TransactionLog(Entity):
    __alias__ = "id"
    id = Integer()  # Block index / transaction ID
    kind = String()  # "transfer", "mint", "burn"
    timestamp = Integer()  # Nanoseconds since epoch
    from_owner = String()  # Sender principal (empty for mint)
    from_subaccount = String()  # Hex-encoded subaccount or empty
    to_owner = String()  # Recipient principal
    to_subaccount = String()  # Hex-encoded subaccount or empty
    amount = Integer()
    fee = Integer()
    memo = String()  # Hex-encoded memo or empty


# Register entity types
Database.get_instance().register_entity_type(TokenBalance)
Database.get_instance().register_entity_type(TokenConfig)
Database.get_instance().register_entity_type(TransactionLog)


# ICRC-1 Types
MetadataEntry = Tuple[text, text]


class Account(Record):
    owner: Principal
    subaccount: Opt[blob]


class TransferArgs(Record):
    from_subaccount: Opt[blob]
    to: Account
    amount: nat
    fee: Opt[nat]
    memo: Opt[blob]
    created_at_time: Opt[nat64]


class BadFeeError(Record):
    expected_fee: nat


class BadBurnError(Record):
    min_burn_amount: nat


class InsufficientFundsError(Record):
    balance: nat


class CreatedInFutureError(Record):
    ledger_time: nat64


class DuplicateError(Record):
    duplicate_of: nat


class GenericError(Record):
    error_code: nat
    message: text


# The standard ICRC-1 TransferError. The token never produces BadBurn or
# TemporarilyUnavailable: they are declared so clients decode the full type.
class TransferError(Variant, total=False):
    BadFee: "BadFeeError"
    BadBurn: "BadBurnError"
    InsufficientFunds: "InsufficientFundsError"
    TooOld: null
    CreatedInFuture: "CreatedInFutureError"
    Duplicate: "DuplicateError"
    TemporarilyUnavailable: null
    GenericError: "GenericError"


class TransferResult(Variant, total=False):
    Ok: nat
    Err: TransferError


class MintArgs(Record):
    to: Account
    amount: nat


class MintResult(Record):
    success: bool
    new_balance: Opt[nat]
    error: Opt[text]
    block_index: Opt[nat]


class TokenMetadataRecord(Record):
    name: text
    symbol: text
    decimals: nat8
    fee: nat
    total_supply: nat


class InitArgs(Record):
    name: text
    symbol: text
    decimals: nat8
    total_supply: nat
    fee: nat
    test: Opt[bool]


class HolderInfo(Record):
    address: text
    balance: nat


class TokenDistribution(Record):
    holders: Vec["HolderInfo"]
    total_supply: nat
    holder_count: nat


# Token configuration
TOKEN_NAME = "Simple Token"
TOKEN_SYMBOL = "SMPL"
TOKEN_DECIMALS: nat8 = 8
TOKEN_FEE: nat = 10_000

# ICRC-1: a transfer that says when it was created is answered with Duplicate if it is repeated within the window.
TX_WINDOW = 24 * 3600 * 10**9  # nanoseconds
PERMITTED_DRIFT = 2 * 60 * 10**9

MAX_HISTORY = 1000  # the most transactions get_account_transactions answers at once

NOT_AN_AMOUNT = "The amount must be a whole number, not negative and below 2^128"


def is_amount(value) -> bool:
    # basilisk hands over the type the caller wrote: a declared nat can arrive as an int or a float.
    return type(value) is int and 0 <= value < 2**128


def check_blob(name, value, limit) -> None:
    if value is not None and (type(value) is not bytes or len(value) > limit):
        ic.trap(f"The {name} must be a blob of at most {limit} bytes")


class TokenHelper:
    @staticmethod
    def get_account_key(owner, subaccount=None):
        check_blob("subaccount", subaccount, 32)
        sub = subaccount.hex() if subaccount else "default"
        return f"{owner}:{sub}"

    @staticmethod
    def get_balance(owner, subaccount=None):
        key = TokenHelper.get_account_key(owner, subaccount)
        balance = TokenBalance[key]
        if balance:
            return balance.amount or 0
        return 0

    @staticmethod
    def set_balance(owner, balance_amount, subaccount=None):
        key = TokenHelper.get_account_key(owner, subaccount)
        balance = TokenBalance[key]
        if balance:
            balance.amount = balance_amount
        else:
            TokenBalance(id=key, amount=balance_amount)

    @staticmethod
    def get_total_supply():
        config = TokenConfig["total_supply"]
        if config and config.value:
            return int(config.value)
        return 0

    @staticmethod
    def set_total_supply(supply):
        config = TokenConfig["total_supply"]
        if config:
            config.value = str(supply)
        else:
            TokenConfig(key="total_supply", value=str(supply))


class OwnerHelper:
    @staticmethod
    def get_owner():
        config = TokenConfig["owner"]
        if config and config.value:
            return config.value
        return None

    @staticmethod
    def set_owner(owner):
        config = TokenConfig["owner"]
        if config:
            config.value = owner
        else:
            TokenConfig(key="owner", value=owner)

    @staticmethod
    def is_owner(principal):
        return principal == OwnerHelper.get_owner()


class TransactionHelper:
    @staticmethod
    def get_next_block_index():
        config = TokenConfig["next_block_index"]
        if config and config.value:
            return int(config.value)
        return 0

    @staticmethod
    def increment_block_index():
        current = TransactionHelper.get_next_block_index()
        config = TokenConfig["next_block_index"]
        if config:
            config.value = str(current + 1)
        else:
            TokenConfig(key="next_block_index", value=str(current + 1))
        return current

    @staticmethod
    def log_transaction(
        kind: str,
        from_owner: str,
        from_subaccount: bytes,
        to_owner: str,
        to_subaccount: bytes,
        amount: int,
        fee: int,
        memo: bytes = None,
    ) -> int:
        """Log a transaction and return its block index."""
        block_index = TransactionHelper.increment_block_index()
        timestamp = ic.time()  # Nanoseconds since epoch

        TransactionLog(
            id=block_index,
            kind=kind,
            timestamp=timestamp,
            from_owner=from_owner or "",
            from_subaccount=from_subaccount.hex() if from_subaccount else "",
            to_owner=to_owner,
            to_subaccount=to_subaccount.hex() if to_subaccount else "",
            amount=amount,
            fee=fee,
            memo=memo.hex() if memo else "",
        )

        TransactionHelper.index_blocks()

        logger.info(f"Logged {kind} transaction #{block_index}: {amount} tokens")
        return block_index

    @staticmethod
    def index_blocks():
        """Add each block that is not in it yet to its accounts' lists of blocks, in stable memory."""
        # Rows, not entities: ic-python-db keeps each entity it loads in memory.
        db = Database.get_instance()
        done = int(storage.get("history_blocks") or 0)
        for block_index in range(done, TransactionHelper.get_next_block_index()):
            row_id = db.load("TransactionLog_id_alias", str(block_index))
            row = db.load("TransactionLog", row_id)
            accounts = {
                f"{row['from_owner']}:{row['from_subaccount']}",
                f"{row['to_owner']}:{row['to_subaccount']}",
            }
            for account in sorted(accounts - {":"}):
                count = int(storage.get(f"history@{account}") or 0)
                storage.insert(f"history@{account}#{count}", str(block_index))
                storage.insert(f"history@{account}", str(count + 1))
            storage.insert("history_blocks", str(block_index + 1))

    @staticmethod
    def get_transactions_for_account(
        owner: str, subaccount: bytes = None, start: int = None, max_results: int = 20
    ):
        """The newest transactions of an account, before block start if given: at most MAX_HISTORY."""
        account = f"history@{owner}:{subaccount.hex() if subaccount else ''}"
        first, end = 0, int(storage.get(account) or 0)
        while start is not None and first < end:
            middle = (first + end) // 2
            if int(storage.get(f"{account}#{middle}")) < start:
                first = middle + 1
            else:
                end = middle
        first = max(end - min(max_results, MAX_HISTORY), 0)
        return [
            TransactionLog["id", storage.get(f"{account}#{n}")]
            for n in reversed(range(first, end))
        ]


class RecentTransfers:
    """The block of each dated transfer that can still be repeated, in stable memory: by the hash of
    the transfer (recent@<hash>), and in the order they came (recent@<n>), to take the old ones out.
    """

    @staticmethod
    def key(caller, args):
        to = args["to"]
        fields = [caller, args.get("from_subaccount"), to["owner"].to_str()]
        fields += [to.get("subaccount"), args["amount"], args.get("fee")]
        fields += [args.get("memo"), args["created_at_time"]]
        return f"recent@{sha256(repr(fields).encode()).hexdigest()}"

    @staticmethod
    def refusal(key, created_at_time):
        """The ICRC-1 error for a dated transfer that is too old, too new or done already, or None."""
        now = ic.time()
        if created_at_time < now - TX_WINDOW - PERMITTED_DRIFT:
            return TransferError(TooOld=None)
        if created_at_time > now + PERMITTED_DRIFT:
            return TransferError(CreatedInFuture=CreatedInFutureError(ledger_time=now))
        block_index = storage.get(key)
        if block_index is not None:
            return TransferError(
                Duplicate=DuplicateError(duplicate_of=int(block_index))
            )
        return None

    @staticmethod
    def add(key, block_index):
        """Remember a dated transfer, and take out up to two that a repeat of would be too old."""
        now = ic.time()
        first, end = (int(n) for n in (storage.get("recent") or "0 0").split())
        for _ in range(2):
            oldest = storage.get(f"recent@{first}")
            if oldest is None:
                break
            time, old_key = oldest.split()
            if int(time) >= now - TX_WINDOW - 2 * PERMITTED_DRIFT:
                break
            storage.remove(old_key)
            storage.remove(f"recent@{first}")
            first += 1
        storage.insert(key, str(block_index))
        storage.insert(f"recent@{end}", f"{now} {key}")
        storage.insert("recent", f"{first} {end + 1}")


@init
def init_(args: InitArgs) -> void:
    logger.info("Initializing token canister")
    deployer = ic.caller().to_str()
    OwnerHelper.set_owner(deployer)
    TokenHelper.set_balance(deployer, args["total_supply"])
    TokenHelper.set_total_supply(args["total_supply"])
    TokenConfig(key="name", value=args["name"])
    TokenConfig(key="symbol", value=args["symbol"])
    TokenConfig(key="decimals", value=str(args["decimals"]))
    TokenConfig(key="fee", value=str(args["fee"]))
    if args.get("test"):
        TokenConfig(key="test", value="true")
        logger.info("Test mode enabled - public minting allowed")
    logger.info(
        f"Token '{args['name']}' initialized. Supply: {args['total_supply']} to {deployer}"
    )


@post_upgrade
def post_upgrade_() -> void:
    # Builds on basilisk 0.10 (ic-python-token v0.6.0 and earlier) kept the ledger in
    # another stable-memory layout, which this build cannot read: an upgrade from one
    # finds no ledger. Trapping makes the IC refuse the upgrade and keep the old module
    # and its memory, rather than leave an empty ledger.
    if OwnerHelper.get_owner() is None:
        ic.trap("Refusing the upgrade: no ledger in stable memory to keep")
    TransactionHelper.index_blocks()


@query
def icrc1_name() -> text:
    config = TokenConfig["name"]
    return config.value if config and config.value else TOKEN_NAME


@query
def icrc1_symbol() -> text:
    config = TokenConfig["symbol"]
    return config.value if config and config.value else TOKEN_SYMBOL


@query
def icrc1_decimals() -> nat8:
    config = TokenConfig["decimals"]
    return int(config.value) if config and config.value else TOKEN_DECIMALS


@query
def icrc1_fee() -> nat:
    config = TokenConfig["fee"]
    return int(config.value) if config and config.value else TOKEN_FEE


@query
def icrc1_total_supply() -> nat:
    return TokenHelper.get_total_supply()


@query
def icrc1_minting_account() -> Opt[Account]:
    return None


@query
def icrc1_balance_of(account: Account) -> nat:
    owner_str = account["owner"].to_str()
    return TokenHelper.get_balance(owner_str, account.get("subaccount"))


@query
def icrc1_metadata() -> Vec[MetadataEntry]:
    return [
        ("icrc1:name", icrc1_name()),
        ("icrc1:symbol", icrc1_symbol()),
        ("icrc1:decimals", str(icrc1_decimals())),
        ("icrc1:fee", str(icrc1_fee())),
    ]


@query
def icrc1_supported_standards() -> Vec[MetadataEntry]:
    return [
        ("ICRC-1", "https://github.com/dfinity/ICRC-1"),
    ]


@update
def icrc1_transfer(args: TransferArgs) -> TransferResult:
    if not is_amount(args["amount"]):
        return TransferResult(
            Err=TransferError(
                GenericError=GenericError(error_code=1, message=NOT_AN_AMOUNT)
            )
        )
    check_blob("memo", args.get("memo"), 64)

    caller = ic.caller().to_str()
    logger.info(
        f"Transfer request: {caller} -> {args['to']['owner'].to_str()}, amount: {args['amount']}"
    )

    fee = icrc1_fee()
    if args.get("fee") is not None and args["fee"] != fee:
        logger.warning(f"Bad fee: not {fee}")
        return TransferResult(Err=TransferError(BadFee=BadFeeError(expected_fee=fee)))

    dated = args.get("created_at_time") is not None
    if dated:
        recent_key = RecentTransfers.key(caller, args)
        refusal = RecentTransfers.refusal(recent_key, args["created_at_time"])
        if refusal is not None:
            return TransferResult(Err=refusal)

    sender_balance = TokenHelper.get_balance(caller, args.get("from_subaccount"))
    total_deduction = args["amount"] + fee

    if sender_balance < total_deduction:
        logger.warning(f"Insufficient balance: {sender_balance} < {total_deduction}")
        return TransferResult(
            Err=TransferError(
                InsufficientFunds=InsufficientFundsError(balance=sender_balance)
            )
        )

    recipient = args["to"]["owner"].to_str()

    TokenHelper.set_balance(
        caller, sender_balance - total_deduction, args.get("from_subaccount")
    )
    # Read after the debit: when sender and recipient are the same account,
    # only the fee must leave it.
    recipient_balance = TokenHelper.get_balance(recipient, args["to"].get("subaccount"))
    TokenHelper.set_balance(
        recipient, recipient_balance + args["amount"], args["to"].get("subaccount")
    )

    current_supply = TokenHelper.get_total_supply()
    TokenHelper.set_total_supply(current_supply - fee)

    # Log the transaction for indexer
    block_index = TransactionHelper.log_transaction(
        kind="transfer",
        from_owner=caller,
        from_subaccount=args.get("from_subaccount"),
        to_owner=recipient,
        to_subaccount=args["to"].get("subaccount"),
        amount=args["amount"],
        fee=fee,
        memo=args.get("memo"),
    )
    if dated:
        RecentTransfers.add(recent_key, block_index)

    logger.info(
        f"Transfer successful: {args['amount']} tokens transferred, block_index={block_index}"
    )

    return TransferResult(Ok=block_index)


@update
def mint(args: MintArgs) -> MintResult:
    caller = ic.caller().to_str()
    test_mode = TokenConfig["test"] and TokenConfig["test"].value == "true"
    if not OwnerHelper.is_owner(caller) and not test_mode:
        logger.warning(f"Unauthorized mint attempt by {caller}")
        return MintResult(
            success=False,
            new_balance=None,
            error="Only the token owner can mint tokens",
            block_index=None,
        )

    if not is_amount(args["amount"]):
        return MintResult(
            success=False, new_balance=None, error=NOT_AN_AMOUNT, block_index=None
        )

    logger.info(
        f"Mint request from {caller}: {args['amount']} to {args['to']['owner'].to_str()}"
    )
    recipient = args["to"]["owner"].to_str()
    current_balance = TokenHelper.get_balance(recipient, args["to"].get("subaccount"))
    new_balance = current_balance + args["amount"]

    TokenHelper.set_balance(recipient, new_balance, args["to"].get("subaccount"))

    current_supply = TokenHelper.get_total_supply()
    TokenHelper.set_total_supply(current_supply + args["amount"])

    # Log the mint transaction for indexer
    block_index = TransactionHelper.log_transaction(
        kind="mint",
        from_owner="",  # No sender for mints
        from_subaccount=None,
        to_owner=recipient,
        to_subaccount=args["to"].get("subaccount"),
        amount=args["amount"],
        fee=0,
        memo=None,
    )

    logger.info(
        f"Minted {args['amount']} tokens to {recipient}. New balance: {new_balance}, block_index={block_index}"
    )

    return MintResult(
        success=True, new_balance=new_balance, error=None, block_index=block_index
    )


@query
def get_owner() -> text:
    owner = OwnerHelper.get_owner()
    return owner if owner else ""


@query
def get_token_info() -> TokenMetadataRecord:
    return TokenMetadataRecord(
        name=TOKEN_NAME,
        symbol=TOKEN_SYMBOL,
        decimals=TOKEN_DECIMALS,
        fee=icrc1_fee(),
        total_supply=TokenHelper.get_total_supply(),
    )


@query
def get_my_balance() -> nat:
    return TokenHelper.get_balance(ic.caller().to_str())


@query
def get_my_principal() -> text:
    return ic.caller().to_str()


@query
def is_test_mode() -> bool:
    config = TokenConfig["test"]
    return config is not None and config.value == "true"


@query
def get_token_distribution() -> TokenDistribution:
    """Get all token holders and their balances for distribution visualization."""
    holders = []

    for balance in TokenBalance.instances():
        if balance.amount and balance.amount > 0:
            holders.append(HolderInfo(address=balance.id, balance=balance.amount))

    # Sort by balance descending
    holders.sort(key=lambda h: h["balance"], reverse=True)

    return TokenDistribution(
        holders=holders,
        total_supply=TokenHelper.get_total_supply(),
        holder_count=len(holders),
    )


# ============================================================================
# ICRC-3 Indexer Types and Methods (for transaction history)
# ============================================================================


class Spender(Record):
    owner: Principal
    subaccount: Opt[blob]


class IndexerTransfer(Record):
    to: Account
    fee: Opt[nat]
    from_: Account
    memo: Opt[Vec[nat8]]
    created_at_time: Opt[nat]
    amount: nat
    spender: Opt[Spender]


class IndexerMint(Record):
    to: Account
    memo: Opt[Vec[nat8]]
    created_at_time: Opt[nat]
    amount: nat


class IndexerBurn(Record):
    from_: Account
    memo: Opt[Vec[nat8]]
    created_at_time: Opt[nat]
    amount: nat
    spender: Opt[Spender]


class IndexerTransaction(Record):
    burn: Opt[IndexerBurn]
    kind: text
    mint: Opt[IndexerMint]
    approve: Opt[nat]  # Simplified - not implementing approvals
    timestamp: nat
    transfer: Opt[IndexerTransfer]


class AccountTransaction(Record):
    id: nat
    transaction: IndexerTransaction


class GetAccountTransactionsRequest(Record):
    account: Account
    start: Opt[nat]
    max_results: nat


class GetAccountTransactionsResponse(Record):
    balance: nat
    transactions: Vec[AccountTransaction]
    oldest_tx_id: Opt[nat]


class GetTransactionsResult(Variant, total=False):
    Ok: GetAccountTransactionsResponse
    Err: text


@query
def get_account_transactions(
    request: GetAccountTransactionsRequest,
) -> GetTransactionsResult:
    """
    ICRC-3 compatible method to get transaction history for an account.
    This is the indexer interface that the vault extension expects.
    """
    owner_str = request["account"]["owner"].to_str()
    subaccount = request["account"].get("subaccount")
    start = request.get("start")
    max_results = request.get("max_results") if request.get("max_results") else 20

    logger.info(
        f"get_account_transactions: owner={owner_str}, start={start}, max_results={max_results}"
    )

    # Get transactions for this account
    txs = TransactionHelper.get_transactions_for_account(
        owner=owner_str,
        subaccount=subaccount,
        start=start,
        max_results=max_results,
    )

    # Convert to AccountTransaction format
    account_transactions = []
    oldest_tx_id = None

    for tx in txs:
        # Track oldest transaction ID
        if oldest_tx_id is None or tx.id < oldest_tx_id:
            oldest_tx_id = tx.id

        # Build the transaction record based on kind
        if tx.kind == "transfer":
            from_subaccount = (
                bytes.fromhex(tx.from_subaccount) if tx.from_subaccount else None
            )
            to_subaccount = (
                bytes.fromhex(tx.to_subaccount) if tx.to_subaccount else None
            )

            transfer_record = IndexerTransfer(
                to=Account(
                    owner=Principal.from_str(tx.to_owner), subaccount=to_subaccount
                ),
                fee=tx.fee if tx.fee else None,
                from_=Account(
                    owner=Principal.from_str(tx.from_owner), subaccount=from_subaccount
                ),
                memo=None,
                created_at_time=tx.timestamp,
                amount=tx.amount,
                spender=None,
            )

            indexer_tx = IndexerTransaction(
                burn=None,
                kind="transfer",
                mint=None,
                approve=None,
                timestamp=tx.timestamp,
                transfer=transfer_record,
            )
        elif tx.kind == "mint":
            to_subaccount = (
                bytes.fromhex(tx.to_subaccount) if tx.to_subaccount else None
            )

            mint_record = IndexerMint(
                to=Account(
                    owner=Principal.from_str(tx.to_owner), subaccount=to_subaccount
                ),
                memo=None,
                created_at_time=tx.timestamp,
                amount=tx.amount,
            )

            indexer_tx = IndexerTransaction(
                burn=None,
                kind="mint",
                mint=mint_record,
                approve=None,
                timestamp=tx.timestamp,
                transfer=None,
            )
        else:
            # Unknown transaction type, skip
            continue

        account_transactions.append(
            AccountTransaction(
                id=tx.id,
                transaction=indexer_tx,
            )
        )

    # Get current balance
    balance = TokenHelper.get_balance(owner_str, subaccount)

    response = GetAccountTransactionsResponse(
        balance=balance,
        transactions=account_transactions,
        oldest_tx_id=oldest_tx_id,
    )

    logger.info(
        f"Returning {len(account_transactions)} transactions, balance={balance}"
    )

    return GetTransactionsResult(Ok=response)


# ============================================================================
# Transaction Explorer Types and Methods
# ============================================================================


class TransactionInfo(Record):
    id: nat
    kind: text
    timestamp: nat
    from_address: text
    to_address: text
    amount: nat
    fee: nat


class TransactionListResponse(Record):
    transactions: Vec[TransactionInfo]
    total_count: nat
    page: nat
    page_size: nat
    has_more: bool


class TransactionDetailResponse(Record):
    id: nat
    kind: text
    timestamp: nat
    from_owner: text
    from_subaccount: text
    to_owner: text
    to_subaccount: text
    amount: nat
    fee: nat
    memo: text


@query
def get_transactions(page: nat, page_size: nat) -> TransactionListResponse:
    """Get paginated list of all transactions."""
    if page_size == 0:
        page_size = 20
    if page_size > 100:
        page_size = 100

    total_count = TransactionHelper.get_next_block_index()
    end = max(total_count - page * page_size, 0)

    transactions = []
    for block_index in reversed(range(max(end - page_size, 0), end)):
        tx = TransactionLog["id", block_index]
        from_addr = tx.from_owner
        if tx.from_subaccount:
            from_addr = f"{from_addr}:{tx.from_subaccount[:8]}"

        to_addr = tx.to_owner
        if tx.to_subaccount:
            to_addr = f"{to_addr}:{tx.to_subaccount[:8]}"

        transactions.append(
            TransactionInfo(
                id=tx.id,
                kind=tx.kind,
                timestamp=tx.timestamp,
                from_address=from_addr,
                to_address=to_addr,
                amount=tx.amount,
                fee=tx.fee or 0,
            )
        )

    return TransactionListResponse(
        transactions=transactions,
        total_count=total_count,
        page=page,
        page_size=page_size,
        has_more=end > page_size,
    )


@query
def get_transaction(tx_id: nat) -> Opt[TransactionDetailResponse]:
    """Get details of a specific transaction by ID."""
    tx = TransactionLog["id", tx_id]
    if tx is None:
        return None

    return TransactionDetailResponse(
        id=tx.id,
        kind=tx.kind,
        timestamp=tx.timestamp,
        from_owner=tx.from_owner,
        from_subaccount=tx.from_subaccount,
        to_owner=tx.to_owner,
        to_subaccount=tx.to_subaccount,
        amount=tx.amount,
        fee=tx.fee or 0,
        memo=tx.memo or "",
    )


@query
def get_top_holders(limit: nat) -> Vec[HolderInfo]:
    """Get the top N token holders by balance."""
    if limit == 0:
        limit = 10
    if limit > 100:
        limit = 100

    holders = []
    for balance in TokenBalance.instances():
        if balance.amount and balance.amount > 0:
            holders.append(HolderInfo(address=balance.id, balance=balance.amount))

    holders.sort(key=lambda h: h["balance"], reverse=True)
    return holders[:limit]
