"""Saves `SeedData` through a SQLAlchemy session (tasks 6 and 7).

Insert-only: rows are matched on their natural keys, missing ones are inserted and
existing ones are reused untouched, so a re-run changes nothing and edits to seed rows
survive. The writer only flushes; the caller owns the transaction (commit or rollback).
Scenario transactions are written like any others; the scenario manifest is not written.
"""

from dataclasses import dataclass

from seed_generator import SeedData
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from budgeter.core.models import (
    Account,
    Category,
    Connection,
    ConnectionStatus,
    Merchant,
    Provider,
    Transaction,
    User,
)

# The tables the seed writes, in insert order.
SEED_TABLES = ("users", "connections", "accounts", "categories", "merchants", "transactions")


@dataclass
class TableCount:
    created: int = 0
    existing: int = 0


def _seed_connection(session: Session, user_id: int) -> Connection | None:
    """The user's oldest `seed` connection: the one the writer uses."""
    return session.scalars(
        select(Connection)
        .where(Connection.user_id == user_id, Connection.provider == Provider.SEED)
        .order_by(Connection.id)
        .limit(1)
    ).one_or_none()


def stale_balances(session: Session, data: SeedData) -> list[str]:
    """Names of seed accounts whose stored balance differs from the generated one.

    Read-only: the writer never updates a balance. A database seeded before task 7 (fixed
    balances, no transfers) shows up here until its volume is reset and seeded again.
    """
    stale = []
    for seed_account in data.accounts:
        user_id = session.scalar(select(User.id).where(User.email == seed_account.user_email))
        connection = _seed_connection(session, user_id) if user_id is not None else None
        if connection is None:
            continue
        account = session.scalars(
            select(Account).where(
                Account.connection_id == connection.id,
                Account.provider_account_id == seed_account.provider_account_id,
            )
        ).one_or_none()
        if account is not None and account.balance != seed_account.balance:
            stale.append(seed_account.name)
    return stale


def write_seed(session: Session, data: SeedData) -> dict[str, TableCount]:
    """Insert whatever part of `data` is missing. Returns per-table created/existing counts."""
    counts = {table: TableCount() for table in SEED_TABLES}

    # Users, by email.
    emails = [user.email for user in data.users]
    users = {u.email: u for u in session.scalars(select(User).where(User.email.in_(emails)))}
    for seed_user in data.users:
        if seed_user.email in users:
            counts["users"].existing += 1
            continue
        user = User(email=seed_user.email, password_hash=seed_user.password_hash)
        session.add(user)
        users[seed_user.email] = user
        counts["users"].created += 1
    session.flush()

    # One `seed` connection per user; if several exist, the oldest is reused.
    connections: dict[str, Connection] = {}
    for seed_user in data.users:
        user = users[seed_user.email]
        connection = _seed_connection(session, user.id)
        if connection is None:
            connection = Connection(
                user_id=user.id,
                provider=Provider.SEED,
                status=ConnectionStatus.ACTIVE,
                encrypted_token=None,
            )
            session.add(connection)
            counts["connections"].created += 1
        else:
            counts["connections"].existing += 1
        connections[seed_user.email] = connection
    session.flush()

    # Accounts, by (connection_id, provider_account_id).
    account_ids: dict[str, int] = {}
    for seed_account in data.accounts:
        connection = connections[seed_account.user_email]
        account = session.scalars(
            select(Account).where(
                Account.connection_id == connection.id,
                Account.provider_account_id == seed_account.provider_account_id,
            )
        ).one_or_none()
        if account is None:
            account = Account(
                connection_id=connection.id,
                provider_account_id=seed_account.provider_account_id,
                name=seed_account.name,
                type=seed_account.type,
                owner_tag=seed_account.owner_tag,
                balance=seed_account.balance,
                currency=seed_account.currency,
            )
            session.add(account)
            session.flush()
            counts["accounts"].created += 1
        else:
            counts["accounts"].existing += 1
        account_ids[seed_account.provider_account_id] = account.id

    # Categories, by name.
    names = [c.name for c in data.categories]
    categories = {
        c.name: c for c in session.scalars(select(Category).where(Category.name.in_(names)))
    }
    for seed_category in data.categories:
        if seed_category.name in categories:
            counts["categories"].existing += 1
            continue
        category = Category(name=seed_category.name, group_name=seed_category.group_name)
        session.add(category)
        categories[seed_category.name] = category
        counts["categories"].created += 1

    # Merchants, by normalized_name.
    merchant_names = [m.normalized_name for m in data.merchants]
    merchants = {
        m.normalized_name: m
        for m in session.scalars(
            select(Merchant).where(Merchant.normalized_name.in_(merchant_names))
        )
    }
    for seed_merchant in data.merchants:
        if seed_merchant.normalized_name in merchants:
            counts["merchants"].existing += 1
            continue
        merchant = Merchant(normalized_name=seed_merchant.normalized_name)
        session.add(merchant)
        merchants[seed_merchant.normalized_name] = merchant
        counts["merchants"].created += 1
    session.flush()

    # Transactions, by (provider, provider_txn_id). Bulk insert, since there are thousands.
    txn_ids = [t.provider_txn_id for t in data.transactions]
    existing = set(
        session.scalars(
            select(Transaction.provider_txn_id).where(
                Transaction.provider == Provider.SEED,
                Transaction.provider_txn_id.in_(txn_ids),
            )
        )
    )
    rows = [
        {
            "account_id": account_ids[t.account],
            "provider": Provider.SEED,
            "provider_txn_id": t.provider_txn_id,
            "date": t.date,
            "amount": t.amount,
            "merchant_raw": t.merchant_raw,
            "merchant_id": merchants[t.merchant].id if t.merchant else None,
            "category_id": categories[t.category].id if t.category else None,
            "is_transfer": False,
            "notes": None,
        }
        for t in data.transactions
        if t.provider_txn_id not in existing
    ]
    if rows:
        session.execute(insert(Transaction), rows)
    counts["transactions"].created = len(rows)
    counts["transactions"].existing = len(data.transactions) - len(rows)
    session.flush()
    return counts
