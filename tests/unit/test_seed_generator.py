"""Task 6: the seed generator and catalog, checked without a database.

Task 7 added scenario transactions (`seed-scn-` ids, tested in `test_seed_scenarios.py`).
The task 6 rules about `merchant_raw`, the uncategorized share and purchase accounts now
apply to everyday rows only, and balances are computed instead of fixed.

Task 60 narrowed two more task 6 rules to everyday rows: amounts inside the merchant's
catalog range (a refund is positive while its merchant's range is negative), and two or
more distinct `merchant_raw` values per merchant in the generated data (for the merchants
in `catalog.MERCHANTS`; the scenario-only merchants appear once or with one description).
"""

import ast
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import pytest
import seed_catalog as catalog
import seed_generator
from seed_generator import generate_seed_data, months
from seed_scenarios import SCENARIO_TXN_ID_PREFIX

from budgeter.core.models import AccountType, OwnerTag

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

INCOME_CATEGORIES = {catalog.PAYCHECK, catalog.SAVINGS_INTEREST}


@pytest.fixture(scope="module")
def data():
    return generate_seed_data()


@pytest.fixture(scope="module")
def txns(data):
    return data.transactions


@pytest.fixture(scope="module")
def everyday(txns):
    """Task 6's transactions: everything except the task 7 scenario rows."""
    return [t for t in txns if not t.provider_txn_id.startswith(SCENARIO_TXN_ID_PREFIX)]


def merchant(name):
    """A merchant from either catalog tuple: everyday or scenario-only (task 60)."""
    return next(
        m for m in (*catalog.MERCHANTS, *catalog.SCENARIO_MERCHANTS) if m.normalized_name == name
    )


def account(provider_account_id):
    return next(a for a in catalog.ACCOUNTS if a.provider_account_id == provider_account_id)


# Household


def test_two_users_on_a_seed_only_domain_with_a_placeholder_hash(data):
    emails = [u.email for u in data.users]
    assert len(emails) == 2 == len(set(emails))
    for user in data.users:
        assert user.email == user.email.lower()
        assert user.email.endswith("@seed.budgeter.test")
        # Not a bcrypt/argon2/pbkdf2-style hash, so no password can match it.
        assert not user.password_hash.startswith("$")
        assert user.password_hash == catalog.PLACEHOLDER_PASSWORD_HASH


def test_accounts_match_the_household_table(data):
    first, second = (u.email for u in data.users)
    got = sorted((a.user_email, a.type, a.owner_tag, a.name) for a in data.accounts)
    assert got == sorted(
        [
            (first, AccountType.CHECKING, OwnerTag.JOINT, "Joint Checking"),
            (first, AccountType.SAVINGS, OwnerTag.JOINT, "Joint Savings"),
            (first, AccountType.CREDIT_CARD, OwnerTag.MINE, "Alex's Credit Card"),
            (first, AccountType.BROKERAGE, OwnerTag.MINE, "Alex's Brokerage"),
            (second, AccountType.CHECKING, OwnerTag.MINE, "Sam's Checking"),
            (second, AccountType.CREDIT_CARD, OwnerTag.MINE, "Sam's Credit Card"),
        ]
    )
    assert all(a.owner_tag is not OwnerTag.PARTNER for a in data.accounts)


def test_accounts_are_usd_with_stable_seed_ids_and_computed_balances(data, txns):
    """Task 7 replaced task 6's fixed balances: opening balance plus every transaction."""
    ids = [a.provider_account_id for a in data.accounts]
    assert len(ids) == len(set(ids))
    for acc in data.accounts:
        assert acc.provider_account_id.startswith("seed-")
        assert acc.currency == "USD"
        for value in (acc.opening_balance, acc.balance):
            assert isinstance(value, Decimal)
            assert value.as_tuple().exponent == -2
        if acc.type is AccountType.CREDIT_CARD:
            assert acc.opening_balance < 0
            assert acc.balance < 0
        else:
            assert acc.opening_balance > 0
            assert acc.balance > 0
        own = sum(t.amount for t in txns if t.account == acc.provider_account_id)
        assert acc.balance == acc.opening_balance + own


def test_brokerage_has_a_balance_and_no_transactions(data, txns):
    (brokerage,) = [a for a in data.accounts if a.type is AccountType.BROKERAGE]
    assert brokerage.balance > 0
    assert brokerage.balance == brokerage.opening_balance
    assert not [t for t in txns if t.account == brokerage.provider_account_id]


# Categories and merchants


def test_categories_cover_the_required_kinds_with_groups(data):
    groups = {c.name: c.group_name for c in data.categories}
    assert len(groups) == len(data.categories)
    for required in (
        catalog.GROCERIES,
        catalog.RESTAURANTS,
        catalog.GAS,
        catalog.SHOPPING,
        catalog.PAYCHECK,
        catalog.SAVINGS_INTEREST,
    ):
        assert groups.get(required)
    assert groups[catalog.PAYCHECK] == "Income"


def test_no_catalog_name_starts_with_test(data):
    names = (
        [c.name for c in data.categories]
        + [c.group_name for c in data.categories]
        + [m.normalized_name for m in data.merchants]
    )
    assert not [n for n in names if n.lower().startswith("test")]


def test_merchants_are_unique_and_map_to_one_known_category(data):
    names = [m.normalized_name for m in data.merchants]
    assert 15 <= len(names) <= 30
    assert len(names) == len(set(names))
    category_names = {c.name for c in data.categories}
    for m in data.merchants:
        assert m.normalized_name == m.normalized_name.strip()
        assert m.category in category_names


def letters(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def test_every_merchant_has_two_distinct_variants_containing_its_name(data):
    seen = {}
    for m in data.merchants:
        assert len(set(m.raw_variants)) == len(m.raw_variants) >= 2
        # A normalizer can map each variant back: it contains the name's first word.
        key = letters(m.normalized_name.split()[0])[:5]
        for variant in m.raw_variants:
            assert key in letters(variant), (m.normalized_name, variant)
            assert seen.setdefault(variant, m.normalized_name) == m.normalized_name


def test_variants_include_every_kind_of_noise(data):
    variants = [(m, v) for m in data.merchants for v in m.raw_variants]
    assert any(re.search(r"#\d{2,}", v) for _, v in variants), "store number"
    for prefix in ("SQ *", "TST*", "POS "):
        assert any(v.startswith(prefix) for _, v in variants), prefix
    assert any(re.search(r" [A-Z][A-Za-z]+ [A-Z]{2}$", v) for _, v in variants), "city, state"
    assert any(
        letters(v) == letters(m.normalized_name) and v != m.normalized_name for m, v in variants
    ), "case or punctuation change"


def test_unknown_merchants_match_no_catalog_variant(data):
    variants = {v for m in data.merchants for v in m.raw_variants}
    assert catalog.UNKNOWN_MERCHANTS
    assert not variants & set(catalog.UNKNOWN_MERCHANTS)


def test_catalog_amount_ranges_never_include_zero(data):
    for m in data.merchants:
        assert m.amount_min <= m.amount_max
        assert m.amount_min > 0 or m.amount_max < 0, m.normalized_name
    assert catalog.UNKNOWN_AMOUNT_MAX < 0


# Transactions


def test_dates_fall_in_the_fixed_range(txns):
    assert min(t.date for t in txns) >= dt.date(2023, 1, 1)
    assert max(t.date for t in txns) <= dt.date(2026, 10, 31)
    assert len(months(catalog.START_DATE, catalog.END_DATE)) == 46


def test_total_count_is_in_range(txns):
    assert 2000 <= len(txns) <= 6000


def test_every_month_has_each_required_kind_and_both_paychecks(data, txns):
    by_month = defaultdict(list)
    for t in txns:
        by_month[(t.date.year, t.date.month)].append(t)
    assert list(by_month) == months(catalog.START_DATE, catalog.END_DATE)

    first, second = (u.email for u in data.users)
    for month, rows in by_month.items():
        categories = Counter(t.category for t in rows)
        for required in (catalog.GROCERIES, catalog.RESTAURANTS, catalog.GAS, catalog.SHOPPING):
            assert categories[required] >= 1, (month, required)
        paid_to = {account(t.account).user_email for t in rows if t.category == catalog.PAYCHECK}
        assert paid_to == {first, second}, month
        assert categories[catalog.SAVINGS_INTEREST] == 1, month


def test_paychecks_interest_and_purchases_go_to_the_right_accounts(txns, everyday):
    paycheck_accounts = defaultdict(set)
    for t in txns:
        if t.category == catalog.PAYCHECK:
            paycheck_accounts[t.merchant].add(t.account)
    assert dict(paycheck_accounts) == {
        catalog.NORTHWIND: {catalog.JOINT_CHECKING},
        catalog.LARKSPUR: {catalog.SAM_CHECKING},
    }
    interest = {t.account for t in txns if t.category == catalog.SAVINGS_INTEREST}
    assert interest == {catalog.JOINT_SAVINGS}
    # Everyday rows only: transfers in and out of savings are scenario rows.
    savings = [t for t in everyday if t.account == catalog.JOINT_SAVINGS]
    assert all(t.category == catalog.SAVINGS_INTEREST for t in savings)
    purchase_accounts = {t.account for t in everyday if t.category not in INCOME_CATEGORIES}
    assert purchase_accounts == {
        catalog.ALEX_CARD,
        catalog.SAM_CARD,
        catalog.JOINT_CHECKING,
        catalog.SAM_CHECKING,
    }


def test_amounts_are_signed_two_place_decimals_inside_the_merchant_range(txns, everyday):
    for t in txns:
        assert isinstance(t.amount, Decimal)
        assert t.amount.as_tuple().exponent == -2
        assert t.amount != 0
    # Inside the merchant's range: everyday rows only (task 60). Scenario amounts, such as
    # a positive refund of a purchase, are checked in test_seed_scenarios.
    for t in everyday:
        if t.merchant:
            m = merchant(t.merchant)
            assert m.amount_min <= t.amount <= m.amount_max, t
    # Signs by category, and the unknown-merchant range, for everyday rows. Scenario
    # rows (transfer legs, uncategorized by design) are checked in test_seed_scenarios.
    variant_owner = {v: m for m in catalog.MERCHANTS for v in m.raw_variants}
    for t in everyday:
        if t.category in INCOME_CATEGORIES:
            assert t.amount > 0
        else:
            assert t.amount < 0
        m = merchant(t.merchant) if t.merchant else variant_owner.get(t.merchant_raw)
        if m is not None:
            assert m.amount_min <= t.amount <= m.amount_max, t
        else:
            assert catalog.UNKNOWN_AMOUNT_MIN <= t.amount <= catalog.UNKNOWN_AMOUNT_MAX, t


def test_merchant_raw_comes_from_the_catalog(everyday):
    """Everyday rows only (task 7): transfer and deposit descriptions are scenario rows.

    The two-raw-values rule covers the merchants in `catalog.MERCHANTS` only (task 60).
    """
    raw_by_merchant = defaultdict(set)
    all_variants = {v for m in catalog.MERCHANTS for v in m.raw_variants}
    for t in everyday:
        if t.merchant:
            assert t.merchant_raw in merchant(t.merchant).raw_variants
            raw_by_merchant[t.merchant].add(t.merchant_raw)
        else:
            assert t.merchant_raw in all_variants | set(catalog.UNKNOWN_MERCHANTS)
    assert set(raw_by_merchant) == {m.normalized_name for m in catalog.MERCHANTS}
    assert all(len(raws) >= 2 for raws in raw_by_merchant.values())


def test_uncategorized_share_and_split(txns, everyday):
    """The share is over everyday rows only (task 7); transfer legs are uncategorized."""
    uncategorized = [t for t in everyday if t.category is None]
    assert 0.03 <= len(uncategorized) / len(everyday) <= 0.08
    assert all(t.merchant is None for t in uncategorized)
    known = {v for m in catalog.MERCHANTS for v in m.raw_variants}
    assert any(t.merchant_raw in known for t in uncategorized)
    assert any(t.merchant_raw in catalog.UNKNOWN_MERCHANTS for t in uncategorized)
    assert not [t for t in uncategorized if t.merchant_raw in scenario_variants()]
    # NULL together, on every row.
    assert all(t.merchant is None for t in txns if t.category is None)
    for t in txns:
        if t.category is not None:
            assert t.merchant is not None
            assert t.category == merchant(t.merchant).category


def scenario_variants():
    return {v for m in catalog.SCENARIO_MERCHANTS for v in m.raw_variants}


def test_scenario_merchants_stay_out_of_the_everyday_draw(data, everyday):
    """Task 60's merchants are only in `SCENARIO_MERCHANTS`, and no everyday row uses them."""
    everyday_names = {m.normalized_name for m in catalog.MERCHANTS}
    scenario_names = {m.normalized_name for m in catalog.SCENARIO_MERCHANTS}
    assert not everyday_names & scenario_names
    assert data.merchants == catalog.MERCHANTS + catalog.SCENARIO_MERCHANTS
    assert not [t for t in everyday if t.merchant in scenario_names]
    assert not [t for t in everyday if t.merchant_raw in scenario_variants()]


def test_task_60_categories_and_merchants(data):
    groups = {c.name: c.group_name for c in data.categories}
    assert groups[catalog.SUBSCRIPTIONS] == "Bills & Utilities"
    assert groups[catalog.INSURANCE] == "Bills & Utilities"
    expected = {
        "Costco": catalog.GROCERIES,
        "Netflix": catalog.SUBSCRIPTIONS,
        "Spotify": catalog.SUBSCRIPTIONS,
        catalog.CASCADE_MUTUAL: catalog.INSURANCE,
        "Best Buy": catalog.SHOPPING,
        "IKEA": catalog.HOME_IMPROVEMENT,
        catalog.NORTHGATE_REPAIR: catalog.HOME_IMPROVEMENT,
    }
    assert {m.normalized_name: m.category for m in catalog.SCENARIO_MERCHANTS} == expected


def test_provider_txn_ids_are_unique_and_prefixed(txns):
    ids = [t.provider_txn_id for t in txns]
    assert len(ids) == len(set(ids))
    assert all(i.startswith("seed-") for i in ids)


# Determinism


def test_two_calls_return_equal_output(data):
    assert generate_seed_data() == data
    assert generate_seed_data().transactions[:5] == data.transactions[:5]


DIGEST_SCRIPT = (
    "import hashlib, seed_generator; "
    "print(hashlib.sha256(repr(seed_generator.generate_seed_data()).encode()).hexdigest())"
)


def test_output_does_not_depend_on_the_environment(data):
    """Another process with a different hash seed, timezone and env gives the same output."""
    expected = hashlib.sha256(repr(data).encode()).hexdigest()
    for hash_seed, tz in (("1", "UTC"), ("12345", "Pacific/Auckland")):
        env = {**os.environ, "PYTHONHASHSEED": hash_seed, "TZ": tz, "PYTHONPATH": str(SCRIPTS)}
        env.pop("DATABASE_URL", None)
        result = subprocess.run(
            [sys.executable, "-c", DIGEST_SCRIPT],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.strip() == expected


def test_generator_uses_only_its_own_random_instance():
    tree = ast.parse((SCRIPTS / "seed_generator.py").read_text())
    calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            calls.add(f"{node.value.id}.{node.attr}")
        if isinstance(node, ast.Name):
            calls.add(node.id)
    random_uses = {c for c in calls if c.startswith("random.")}
    assert random_uses == {"random.Random"}
    for forbidden in ("uuid4", "uuid", "today", "now", "os", "environ", "time"):
        assert not {c for c in calls if forbidden in c.split(".")}, forbidden
    assert "date.today" not in calls and "datetime.now" not in calls


def test_generator_module_does_not_import_database_code():
    tree = ast.parse((SCRIPTS / "seed_generator.py").read_text())
    imported = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    ] + [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [m for m in imported if m.startswith(("sqlalchemy", "budgeter.core.database"))]
    assert seed_generator.RANDOM_SEED == 20230101
