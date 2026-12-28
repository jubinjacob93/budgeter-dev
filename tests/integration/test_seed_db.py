"""Tasks 6, 7 and 60: the seed writer against a real database.

Every test runs inside the rolled-back `db_session`, so no seed rows are left behind, and
none assumes an empty database: they pass whether or not `make seed` has been run.
"""

import dataclasses
import datetime as dt
import os
from decimal import Decimal

import pytest
import seed_catalog as catalog
import seed_scenarios
from seed_generator import SeedData, SeedTransaction, generate_seed_data
from seed_scenarios import SCENARIO_TXN_ID_PREFIX
from seed_writer import SEED_TABLES, stale_balances, write_seed
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DataError

from budgeter.core.models import (
    Account,
    AccountType,
    Category,
    CategoryRule,
    Connection,
    ConnectionStatus,
    Merchant,
    Provider,
    RawTransaction,
    Transaction,
    User,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("DATABASE_URL"),
        reason="DATABASE_URL is not set; start the stack and export DATABASE_URL from .env",
    ),
]


@pytest.fixture(scope="module")
def data():
    return generate_seed_data()


def seed_users(session, data):
    emails = [u.email for u in data.users]
    return session.scalars(select(User).where(User.email.in_(emails)).order_by(User.id)).all()


def seed_connections(session, data):
    """Each seed user's oldest `seed` connection: the one the writer uses."""
    result = {}
    for user in seed_users(session, data):
        result[user.email] = session.scalars(
            select(Connection)
            .where(Connection.user_id == user.id, Connection.provider == Provider.SEED)
            .order_by(Connection.id)
            .limit(1)
        ).one()
    return result


def snapshot(session, data):
    """Every column of every seed row, including ids and created_at."""

    def rows(model, *where):
        columns = [c for c in model.__table__.columns]
        query = select(*columns).where(*where).order_by(*model.__table__.primary_key.columns)
        return [tuple(row) for row in session.execute(query)]

    users = seed_users(session, data)
    connection_ids = [c.id for c in seed_connections(session, data).values()]
    return {
        "users": rows(User, User.id.in_([u.id for u in users])),
        "connections": rows(Connection, Connection.id.in_(connection_ids)),
        "accounts": rows(Account, Account.connection_id.in_(connection_ids)),
        "categories": rows(Category, Category.name.in_([c.name for c in data.categories])),
        "merchants": rows(
            Merchant, Merchant.normalized_name.in_([m.normalized_name for m in data.merchants])
        ),
        "transactions": rows(
            Transaction,
            Transaction.provider == Provider.SEED,
            Transaction.provider_txn_id.in_([t.provider_txn_id for t in data.transactions]),
        ),
    }


def table_counts(session):
    models = {
        "users": User,
        "connections": Connection,
        "accounts": Account,
        "categories": Category,
        "merchants": Merchant,
        "transactions": Transaction,
        "raw_transactions": RawTransaction,
        "category_rules": CategoryRule,
    }
    return {name: session.scalar(select(func.count()).select_from(m)) for name, m in models.items()}


def test_second_run_creates_nothing_and_rows_match_the_generator(db_session, data):
    before = table_counts(db_session)
    first = write_seed(db_session, data)
    after_first = table_counts(db_session)
    second = write_seed(db_session, data)

    # The first run creates exactly what was missing; the second creates nothing.
    assert list(first) == list(SEED_TABLES)
    for table in SEED_TABLES:
        assert after_first[table] - before[table] == first[table].created
        assert second[table].created == 0
    assert table_counts(db_session) == after_first
    expected = {
        "users": len(data.users),
        "connections": len(data.users),
        "accounts": len(data.accounts),
        "categories": len(data.categories),
        "merchants": len(data.merchants),
        "transactions": len(data.transactions),
    }
    assert {t: c.existing for t, c in second.items()} == expected
    assert {t: c.created + c.existing for t, c in first.items()} == expected

    # The stored rows are the generator's output.
    users = {u.email: u for u in seed_users(db_session, data)}
    assert {e: u.password_hash for e, u in users.items()} == {
        u.email: u.password_hash for u in data.users
    }
    connections = seed_connections(db_session, data)
    assert set(connections) == set(users)
    for connection in connections.values():
        assert connection.status is ConnectionStatus.ACTIVE
        assert connection.encrypted_token is None

    stored_accounts = {
        (a.connection.user.email, a.provider_account_id): (
            a.name,
            a.type,
            a.owner_tag,
            a.balance,
            a.currency,
        )
        for a in db_session.scalars(
            select(Account).where(Account.connection_id.in_([c.id for c in connections.values()]))
        )
    }
    for a in data.accounts:
        assert stored_accounts[(a.user_email, a.provider_account_id)] == (
            a.name,
            a.type,
            a.owner_tag,
            a.balance,
            a.currency,
        )

    groups = dict(
        db_session.execute(
            select(Category.name, Category.group_name).where(
                Category.name.in_([c.name for c in data.categories])
            )
        ).all()
    )
    assert groups == {c.name: c.group_name for c in data.categories}

    stored_txns = {
        row.provider_txn_id: SeedTransaction(
            provider_txn_id=row.provider_txn_id,
            account=row.provider_account_id,
            date=row.date,
            amount=row.amount,
            merchant_raw=row.merchant_raw,
            merchant=row.normalized_name,
            category=row.name,
        )
        for row in db_session.execute(
            select(
                Transaction.provider_txn_id,
                Account.provider_account_id,
                Transaction.date,
                Transaction.amount,
                Transaction.merchant_raw,
                Merchant.normalized_name,
                Category.name,
            )
            .join(Account, Transaction.account_id == Account.id)
            .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
            .outerjoin(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.provider == Provider.SEED,
                Transaction.provider_txn_id.in_([t.provider_txn_id for t in data.transactions]),
            )
        )
    }
    assert stored_txns == {t.provider_txn_id: t for t in data.transactions}
    assert [i for i in stored_txns if i.startswith(SCENARIO_TXN_ID_PREFIX)]

    # Task 7: each stored balance is the opening balance plus the stored seed rows.
    for a in data.accounts:
        stored_sum = db_session.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .join(Account, Transaction.account_id == Account.id)
            .where(
                Account.connection_id == connections[a.user_email].id,
                Account.provider_account_id == a.provider_account_id,
                Transaction.provider == Provider.SEED,
            )
        )
        assert stored_accounts[(a.user_email, a.provider_account_id)][3] == (
            a.opening_balance + stored_sum
        )
    flags = db_session.execute(
        select(Transaction.is_transfer, Transaction.notes)
        .where(Transaction.provider == Provider.SEED)
        .where(Transaction.provider_txn_id.in_([t.provider_txn_id for t in data.transactions]))
        .distinct()
    ).all()
    assert flags == [(False, None)]


def test_rerun_changes_no_existing_row_and_keeps_edits(db_session, data):
    write_seed(db_session, data)
    db_session.flush()
    # Edit seed rows the way a user might.
    txn = db_session.scalars(
        select(Transaction).where(
            Transaction.provider == Provider.SEED,
            Transaction.provider_txn_id == data.transactions[0].provider_txn_id,
        )
    ).one()
    txn.notes = "edited after seeding"
    category = db_session.scalars(select(Category).where(Category.name == catalog.GROCERIES)).one()
    category.group_name = "Test Edited Group"
    db_session.flush()
    before = snapshot(db_session, data)
    db_session.expunge_all()

    write_seed(db_session, data)
    db_session.flush()
    db_session.expunge_all()

    assert snapshot(db_session, data) == before
    assert db_session.get(Transaction, txn.id).notes == "edited after seeding"
    assert db_session.get(Category, category.id).group_name == "Test Edited Group"


def test_existing_category_and_merchant_with_a_seed_name_are_reused(db_session, data):
    name = catalog.SHOPPING
    category = db_session.scalars(select(Category).where(Category.name == name)).one_or_none()
    if category is None:
        category = Category(name=name, group_name="Test Preexisting Group")
        db_session.add(category)
    merchant_name = catalog.MERCHANTS[0].normalized_name
    merchant = db_session.scalars(
        select(Merchant).where(Merchant.normalized_name == merchant_name)
    ).one_or_none()
    if merchant is None:
        merchant = Merchant(normalized_name=merchant_name)
        db_session.add(merchant)
    db_session.flush()
    category_row = (category.id, category.group_name, category.created_at)
    merchant_row = (merchant.id, merchant.created_at)

    counts = write_seed(db_session, data)
    db_session.expire_all()

    assert counts["categories"].existing >= 1
    assert counts["merchants"].existing >= 1
    reloaded = db_session.get(Category, category_row[0])
    assert (reloaded.id, reloaded.group_name, reloaded.created_at) == category_row
    reloaded_merchant = db_session.get(Merchant, merchant_row[0])
    assert (reloaded_merchant.id, reloaded_merchant.created_at) == merchant_row
    # Seed transactions point at the reused rows.
    linked = db_session.scalars(
        select(Transaction.category_id)
        .where(Transaction.provider == Provider.SEED, Transaction.merchant_id == merchant.id)
        .distinct()
    ).all()
    assert linked == [
        db_session.scalars(
            select(Category.id).where(Category.name == catalog.MERCHANTS[0].category)
        ).one()
    ]


def test_rows_the_seed_did_not_create_are_untouched(db_session, data):
    other = User(email="t06-other@example.com", password_hash="not-a-real-hash")
    connection = Connection(user=other, provider=Provider.SEED)
    account = Account(
        connection=connection,
        provider_account_id=catalog.JOINT_CHECKING,  # Same id, different connection.
        name="Test Other Checking",
        type=AccountType.CHECKING,
        balance=Decimal("1.00"),
    )
    db_session.add(account)
    db_session.flush()
    before = (account.id, account.name, account.balance, account.created_at)
    counts_before = table_counts(db_session)

    write_seed(db_session, data)
    db_session.expire_all()

    reloaded = db_session.get(Account, before[0])
    assert (reloaded.id, reloaded.name, reloaded.balance, reloaded.created_at) == before
    assert (
        db_session.scalar(
            select(func.count()).select_from(Transaction).where(Transaction.account_id == before[0])
        )
        == 0
    )
    counts_after = table_counts(db_session)
    assert counts_after["raw_transactions"] == counts_before["raw_transactions"]
    assert counts_after["category_rules"] == counts_before["category_rules"]


def failing_data():
    """A tiny household whose last transaction is too long for merchant_raw (500 chars)."""
    user = catalog.SeedUser("t06-rollback@example.com", catalog.PLACEHOLDER_PASSWORD_HASH)
    account = dataclasses.replace(
        catalog.ACCOUNTS[0], user_email=user.email, provider_account_id="t06-rollback-acc"
    )
    category = catalog.SeedCategory("Test Rollback Category", "Test Rollback Group")
    good = SeedTransaction(
        "t06-rollback-1",
        account.provider_account_id,
        dt.date(2024, 1, 2),
        Decimal("-1.00"),
        "TEST ROLLBACK",
        None,
        None,
    )
    bad = dataclasses.replace(good, provider_txn_id="t06-rollback-2", merchant_raw="X" * 501)
    return SeedData((user,), (account,), (category,), (), (good, bad))


def rollback_rows(session):
    return (
        session.scalar(select(func.count()).where(User.email == "t06-rollback@example.com")),
        session.scalar(select(func.count()).where(Category.name == "Test Rollback Category")),
        session.scalar(
            select(func.count()).where(Transaction.provider_txn_id.like("t06-rollback-%"))
        ),
    )


def test_a_failing_step_saves_nothing_from_earlier_steps(db_session):
    with pytest.raises(DataError), db_session.begin_nested():
        write_seed(db_session, failing_data())

    assert rollback_rows(db_session) == (0, 0, 0)


def test_a_database_seeded_by_task_6_gets_the_missing_rows_and_a_balance_warning(db_session, data):
    """Recreate a task 6 database: no scenario rows and Joint Checking's old fixed balance."""
    write_seed(db_session, data)
    db_session.flush()
    assert stale_balances(db_session, data) == []
    scenario_ids = [
        t.provider_txn_id
        for t in data.transactions
        if t.provider_txn_id.startswith(SCENARIO_TXN_ID_PREFIX)
    ]
    db_session.execute(
        delete(Transaction).where(
            Transaction.provider == Provider.SEED, Transaction.provider_txn_id.in_(scenario_ids)
        )
    )
    joint = db_session.scalars(
        select(Account).where(
            Account.connection_id == seed_connections(db_session, data)[catalog.ALEX].id,
            Account.provider_account_id == catalog.JOINT_CHECKING,
        )
    ).one()
    joint.balance = Decimal("8412.37")  # task 6's fixed balance
    db_session.flush()

    counts = write_seed(db_session, data)
    db_session.expire_all()

    assert counts["transactions"].created == len(scenario_ids)
    assert counts["accounts"].created == 0
    assert stale_balances(db_session, data) == ["Joint Checking"]
    assert db_session.get(Account, joint.id).balance == Decimal("8412.37")  # never updated


def test_a_database_seeded_by_task_7_gets_the_task_60_rows_and_a_balance_warning(db_session, data):
    """Recreate a task 7 database: no task 60 categories, merchants or scenario rows, the
    old $7,800 savings transfer, and balances that are not the generated ones."""
    write_seed(db_session, data)
    db_session.flush()
    new_categories = [catalog.SUBSCRIPTIONS, catalog.INSURANCE]
    new_merchants = [m.normalized_name for m in catalog.SCENARIO_MERCHANTS]
    task_7_names = {
        seed_scenarios.CARD_PAYMENT_ALEX,
        seed_scenarios.CARD_PAYMENT_SAM,
        seed_scenarios.TRANSFER_JOINT_TO_SAVINGS,
        seed_scenarios.TRANSFER_SAM_TO_JOINT,
        seed_scenarios.TRANSFER_SAVINGS_WITHDRAWAL,
        seed_scenarios.TRANSFER_DECOY,
    }
    task_60_names = [name for name in data.scenarios if name not in task_7_names]
    task_60_ids = [i for n in task_60_names for i in data.scenarios[n].transaction_ids]
    assert len(task_60_names) == 9
    db_session.execute(
        delete(Transaction).where(
            Transaction.provider == Provider.SEED, Transaction.provider_txn_id.in_(task_60_ids)
        )
    )
    db_session.execute(delete(Merchant).where(Merchant.normalized_name.in_(new_merchants)))
    db_session.execute(delete(Category).where(Category.name.in_(new_categories)))
    old_transfer = Decimal("7800.00")
    for pair in data.scenarios[seed_scenarios.TRANSFER_JOINT_TO_SAVINGS].pairs:
        for txn_id, amount in ((pair.outgoing, -old_transfer), (pair.incoming, old_transfer)):
            db_session.execute(
                Transaction.__table__.update()
                .where(
                    Transaction.provider == Provider.SEED,
                    Transaction.provider_txn_id == txn_id,
                )
                .values(amount=amount)
            )
    connection_id = seed_connections(db_session, data)[catalog.ALEX].id
    old_balances = {
        catalog.JOINT_CHECKING: Decimal("7904.00"),
        catalog.JOINT_SAVINGS: Decimal("1.00"),
    }
    for provider_account_id, balance in old_balances.items():
        db_session.scalars(
            select(Account).where(
                Account.connection_id == connection_id,
                Account.provider_account_id == provider_account_id,
            )
        ).one().balance = balance
    db_session.flush()
    before = snapshot(db_session, data)
    db_session.expunge_all()

    counts = write_seed(db_session, data)
    db_session.flush()
    db_session.expunge_all()

    assert counts["categories"].created == len(new_categories)
    assert counts["merchants"].created == len(new_merchants)
    assert counts["transactions"].created == len(task_60_ids)
    assert counts["accounts"].created == 0 and counts["users"].created == 0
    after = snapshot(db_session, data)
    for table, rows in before.items():
        assert set(rows) <= set(after[table]), f"an existing {table} row changed"
    assert len(after["transactions"]) - len(before["transactions"]) == len(task_60_ids)
    assert stale_balances(db_session, data) == ["Joint Checking", "Joint Savings"]
    # The old transfer rows stay as they were: the writer never updates a row.
    out_id = data.scenarios[seed_scenarios.TRANSFER_JOINT_TO_SAVINGS].pairs[0].outgoing
    stored = db_session.scalar(
        select(Transaction.amount).where(
            Transaction.provider == Provider.SEED, Transaction.provider_txn_id == out_id
        )
    )
    assert stored == -old_transfer
