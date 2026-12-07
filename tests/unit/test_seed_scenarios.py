"""Task 7: seed scenarios (transfers, card payments, a decoy), balances and the manifest.

Checked without a database. Scenarios are found by name in the manifest; no test writes a
scenario transaction id.
"""

import ast
import calendar
import dataclasses
import datetime as dt
import hashlib
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import pytest
import seed_catalog as catalog
from seed_generator import generate_seed_data, months
from seed_scenarios import SCENARIO_TXN_ID_PREFIX

from budgeter.core.models import AccountType

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SCENARIO_DOC = ROOT / "_docs" / "seed-scenarios.md"

# SHA-256 over every field of every everyday transaction, in output order, recorded from
# the task 6 generator at commit 3a08f43 before task 7 changed any generator code.
EVERYDAY_SHA256 = "454ac045929ec5af8861dba93dde48f29f3c47e234a7e4f92c5c4a463947a02f"
EVERYDAY_COUNT = 2417

SCENARIOS = {
    "card_payment_alex",
    "card_payment_sam",
    "transfer_joint_to_savings",
    "transfer_sam_to_joint",
    "transfer_savings_withdrawal",
    "transfer_decoy",
}
TRANSFER_SCENARIOS = SCENARIOS - {"transfer_decoy"}
CARD_SCENARIOS = {
    "card_payment_alex": (catalog.JOINT_CHECKING, catalog.ALEX_CARD),
    "card_payment_sam": (catalog.SAM_CHECKING, catalog.SAM_CARD),
}
ALL_MONTHS = months(catalog.START_DATE, catalog.END_DATE)


@pytest.fixture(scope="module")
def data():
    return generate_seed_data()


@pytest.fixture(scope="module")
def by_id(data):
    return {t.provider_txn_id: t for t in data.transactions}


@pytest.fixture(scope="module")
def everyday(data):
    return [
        t for t in data.transactions if not t.provider_txn_id.startswith(SCENARIO_TXN_ID_PREFIX)
    ]


@pytest.fixture(scope="module")
def scenario_rows(data):
    return [t for t in data.transactions if t.provider_txn_id.startswith(SCENARIO_TXN_ID_PREFIX)]


def legs(data, by_id, name):
    """(outgoing, incoming) transactions for every pair of a scenario."""
    return [(by_id[p.outgoing], by_id[p.incoming]) for p in data.scenarios[name].pairs]


def account(provider_account_id):
    return next(a for a in catalog.ACCOUNTS if a.provider_account_id == provider_account_id)


def month_of(date):
    return (date.year, date.month)


def month_end(year, month):
    return dt.date(year, month, calendar.monthrange(year, month)[1])


# Scenario rows and ids


def everyday_digest(transactions):
    digest = hashlib.sha256()
    for t in transactions:
        fields = (str(getattr(t, f.name)) for f in dataclasses.fields(t))
        digest.update(("\x1f".join(fields) + "\n").encode())
    return digest.hexdigest()


def test_every_everyday_transaction_is_unchanged_since_task_6(everyday):
    assert len(everyday) == EVERYDAY_COUNT
    assert everyday_digest(everyday) == EVERYDAY_SHA256


def test_everyday_rows_come_first_in_output_order(data, everyday):
    assert list(data.transactions[: len(everyday)]) == everyday


def test_scenario_module_has_no_randomness_clock_or_environment():
    """Scenario rows use fixed or derived values, never the everyday random stream."""
    tree = ast.parse((SCRIPTS / "seed_scenarios.py").read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        if isinstance(node, ast.ImportFrom):
            names.add(node.module)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            names.add(f"{node.value.id}.{node.attr}")
        if isinstance(node, ast.Name):
            names.add(node.id)
    for forbidden in ("random", "rng", "uuid", "today", "now", "os", "environ", "time"):
        assert not {n for n in names if forbidden in n.split(".")}, forbidden
    assert not {n for n in names if n.startswith(("sqlalchemy", "budgeter.core.database"))}


def test_scenario_ids_are_prefixed_named_dated_unique_and_stable(data, by_id, everyday):
    ids = [t.provider_txn_id for t in data.transactions]
    assert len(ids) == len(set(ids))
    assert not [t for t in everyday if t.provider_txn_id.startswith(SCENARIO_TXN_ID_PREFIX)]
    for name, scenario in data.scenarios.items():
        for pair in scenario.pairs:
            month = by_id[pair.outgoing].date.strftime("%Y-%m")
            for txn_id in (pair.outgoing, pair.incoming):
                assert txn_id.startswith(SCENARIO_TXN_ID_PREFIX)
                assert name.replace("_", "-") in txn_id
                assert month in txn_id
    again = [t.provider_txn_id for t in generate_seed_data().transactions]
    assert again == ids


def test_scenario_rows_follow_the_sign_and_amount_rules(data, by_id, scenario_rows):
    assert scenario_rows
    for t in scenario_rows:
        assert isinstance(t.amount, Decimal)
        assert t.amount.as_tuple().exponent == -2
        assert t.amount != 0
        assert catalog.START_DATE <= t.date <= catalog.END_DATE
    for scenario in data.scenarios.values():
        for pair in scenario.pairs:
            assert by_id[pair.outgoing].amount < 0
            assert by_id[pair.incoming].amount > 0


BANK_DESCRIPTIONS = re.compile(
    r"^(ONLINE TRANSFER (TO|FROM) (CHK|SAV) \.\.\.\d{4}"
    r"|AUTOPAY PAYMENT( CARD \.\.\.\d{4})?"
    r"|ONLINE PAYMENT TO CARD \.\.\.\d{4}"
    r"|PAYMENT - THANK YOU)$"
)


def test_transfer_and_card_payment_legs_are_uncategorized_bank_descriptions(data, by_id):
    variants = {v for m in catalog.MERCHANTS for v in m.raw_variants}
    for name in TRANSFER_SCENARIOS:
        for out, inc in legs(data, by_id, name):
            for t in (out, inc):
                assert t.category is None and t.merchant is None, t
                assert BANK_DESCRIPTIONS.match(t.merchant_raw), t.merchant_raw
                assert t.merchant_raw not in variants
                assert t.merchant_raw not in catalog.UNKNOWN_MERCHANTS
    # Both card scenarios show a card-side "thank you" or autopay line.
    card_raws = {inc.merchant_raw for n in CARD_SCENARIOS for _, inc in legs(data, by_id, n)}
    assert card_raws == {"PAYMENT - THANK YOU", "AUTOPAY PAYMENT"}


# Scenarios


@pytest.mark.parametrize("name", sorted(CARD_SCENARIOS))
def test_card_payment_every_month_on_the_15th_between_the_right_accounts(data, by_id, name):
    from_account, card = CARD_SCENARIOS[name]
    pairs = legs(data, by_id, name)
    assert [month_of(out.date) for out, _ in pairs] == ALL_MONTHS
    for out, inc in pairs:
        assert out.date.day == 15
        assert (out.account, inc.account) == (from_account, card)
        assert out.amount == -inc.amount


@pytest.mark.parametrize("name", sorted(CARD_SCENARIOS))
def test_card_payment_pays_the_previous_month_in_full(data, by_id, name):
    _, card = CARD_SCENARIOS[name]
    payment_ids = set(data.scenarios[name].transaction_ids)
    net = defaultdict(Decimal)
    for t in data.transactions:
        if t.account == card and t.provider_txn_id not in payment_ids:
            net[month_of(t.date)] += t.amount
    paid = {month_of(out.date): inc.amount for out, inc in legs(data, by_id, name)}

    expected = {}
    for i, month in enumerate(ALL_MONTHS):
        owed = account(card).opening_balance if i == 0 else net[ALL_MONTHS[i - 1]]
        if owed < 0:
            expected[month] = -owed
    assert paid == expected
    # Paid in full every month, so what is owed at the end is October 2026's net total.
    assert account(card).opening_balance < 0
    balance = next(a for a in data.accounts if a.provider_account_id == card).balance
    assert balance == net[ALL_MONTHS[-1]]


@pytest.mark.parametrize(
    ("name", "from_account", "to_account"),
    [
        ("transfer_joint_to_savings", catalog.JOINT_CHECKING, catalog.JOINT_SAVINGS),
        ("transfer_sam_to_joint", catalog.SAM_CHECKING, catalog.JOINT_CHECKING),
    ],
)
def test_monthly_transfer_is_a_fixed_amount_every_month(
    data, by_id, name, from_account, to_account
):
    pairs = legs(data, by_id, name)
    assert [month_of(out.date) for out, _ in pairs] == ALL_MONTHS
    assert len({inc.amount for _, inc in pairs}) == 1
    for out, inc in pairs:
        assert (out.account, inc.account) == (from_account, to_account)
        assert out.amount == -inc.amount


def test_sam_to_joint_crosses_the_two_users_connections(data, by_id):
    for out, inc in legs(data, by_id, "transfer_sam_to_joint"):
        assert account(out.account).user_email != account(inc.account).user_email


def test_savings_withdrawal_is_one_round_transfer_back_to_checking(data, by_id):
    ((out, inc),) = legs(data, by_id, "transfer_savings_withdrawal")
    assert (out.account, inc.account) == (catalog.JOINT_SAVINGS, catalog.JOINT_CHECKING)
    assert inc.amount == -out.amount
    assert inc.amount >= 1000 and inc.amount % 100 == 0


def test_leg_timing(data, by_id):
    pairs = [pair for name in TRANSFER_SCENARIOS for pair in legs(data, by_id, name)]
    gaps = [(inc.date - out.date).days for out, inc in pairs]
    assert min(gaps) >= 0, "an incoming leg is dated before its outgoing leg"
    assert Counter(gaps)[0] > len(pairs) / 2, "most pairs post both legs on the same day"
    delayed = [(out, inc) for out, inc in pairs if 1 <= (inc.date - out.date).days <= 3]
    assert len(delayed) >= 3
    assert len(delayed) == len([g for g in gaps if g]), "no gap longer than 3 days"
    assert any(
        out.date == month_end(*month_of(out.date)) and month_of(inc.date) != month_of(out.date)
        for out, inc in delayed
    ), "no pair crosses a month boundary"


def test_transfer_decoy_is_a_purchase_and_a_same_amount_deposit(data, by_id):
    scenario = data.scenarios["transfer_decoy"]
    ((pair),) = scenario.pairs
    assert pair.is_transfer is False
    purchase, deposit = by_id[pair.outgoing], by_id[pair.incoming]

    merchant = next(m for m in catalog.MERCHANTS if m.normalized_name == purchase.merchant)
    assert purchase.category == merchant.category
    assert purchase.merchant_raw in merchant.raw_variants
    assert merchant.amount_min <= purchase.amount <= merchant.amount_max

    assert deposit.account != purchase.account
    household = {a.provider_account_id for a in catalog.ACCOUNTS}
    assert {deposit.account, purchase.account} <= household
    assert deposit.date == purchase.date + dt.timedelta(days=1)
    assert deposit.amount == -purchase.amount
    assert deposit.category is None and deposit.merchant is None
    assert re.fullmatch(r"MOBILE DEPOSIT REF \d{4}", deposit.merchant_raw)


# Balances


def month_end_balances(data, provider_account_id):
    acc = account(provider_account_id)
    rows = [t for t in data.transactions if t.account == provider_account_id]
    return {
        (year, month): acc.opening_balance
        + sum((t.amount for t in rows if t.date <= month_end(year, month)), Decimal("0.00"))
        for year, month in ALL_MONTHS
    }


def test_opening_balances_and_the_brokerage(data):
    for acc in catalog.ACCOUNTS:
        assert acc.balance is None, "the catalog holds only opening balances"
        assert acc.opening_balance.as_tuple().exponent == -2
        if acc.type is AccountType.CREDIT_CARD:
            assert acc.opening_balance < 0
    (brokerage,) = [a for a in data.accounts if a.type is AccountType.BROKERAGE]
    assert not [t for t in data.transactions if t.account == brokerage.provider_account_id]
    assert brokerage.balance == brokerage.opening_balance


def test_every_balance_is_the_opening_balance_plus_all_transactions(data):
    for acc in data.accounts:
        own = [t.amount for t in data.transactions if t.account == acc.provider_account_id]
        assert acc.balance == acc.opening_balance + sum(own, Decimal("0.00"))
        assert acc.balance == month_end_balances(data, acc.provider_account_id)[ALL_MONTHS[-1]]


@pytest.mark.parametrize(
    "provider_account_id",
    [catalog.JOINT_CHECKING, catalog.JOINT_SAVINGS, catalog.SAM_CHECKING],
)
def test_cash_accounts_never_end_a_month_below_zero(data, provider_account_id):
    ends = month_end_balances(data, provider_account_id)
    assert len(ends) == 46
    assert min(ends.values()) >= 0


@pytest.mark.parametrize("provider_account_id", [catalog.ALEX_CARD, catalog.SAM_CARD])
def test_cards_never_end_a_month_above_zero(data, provider_account_id):
    assert max(month_end_balances(data, provider_account_id).values()) <= 0


@pytest.mark.parametrize("provider_account_id", [catalog.JOINT_CHECKING, catalog.SAM_CHECKING])
def test_checking_never_ends_a_month_above_25000(data, provider_account_id):
    assert max(month_end_balances(data, provider_account_id).values()) <= Decimal("25000.00")


# Manifest and documentation


def test_manifest_names_and_frozen_objects(data):
    assert set(data.scenarios) == SCENARIOS
    with pytest.raises(TypeError):
        data.scenarios["new"] = None  # the mapping is read-only
    for name, scenario in data.scenarios.items():
        assert scenario.name == name
        assert scenario.description and "\n" not in scenario.description
        with pytest.raises(dataclasses.FrozenInstanceError):
            scenario.name = "changed"
        for pair in scenario.pairs:
            assert pair.is_transfer is (name != "transfer_decoy")


def test_every_manifest_id_exists_and_every_scenario_row_has_one_scenario(
    data, by_id, scenario_rows
):
    owners = Counter()
    for scenario in data.scenarios.values():
        ids = scenario.transaction_ids
        assert len(ids) == len(set(ids))
        assert set(ids) <= set(by_id)
        paired = {i for p in scenario.pairs for i in (p.outgoing, p.incoming)}
        assert paired == set(ids)
        owners.update(ids)
    assert set(owners) == {t.provider_txn_id for t in scenario_rows}
    assert set(owners.values()) == {1}


def test_pair_legs_are_equal_and_opposite_on_different_accounts(data, by_id):
    for scenario in data.scenarios.values():
        for pair in scenario.pairs:
            out, inc = by_id[pair.outgoing], by_id[pair.incoming]
            assert out.amount == -inc.amount
            assert out.account != inc.account


def test_manifest_is_equal_on_two_calls(data):
    assert generate_seed_data().scenarios == data.scenarios
    assert generate_seed_data() == data


def documented_names():
    """Scenario names from the first column of the table rows in the scenario doc."""
    return set(re.findall(r"^\| `([a-z0-9_]+)` \|", SCENARIO_DOC.read_text(), re.MULTILINE))


def test_the_scenario_doc_lists_exactly_the_manifest_scenarios(data):
    assert documented_names() == set(data.scenarios)


def test_the_writer_does_not_read_the_manifest():
    tree = ast.parse((SCRIPTS / "seed_writer.py").read_text())
    attributes = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert "scenarios" not in attributes
