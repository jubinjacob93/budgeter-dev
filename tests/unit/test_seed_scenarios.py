"""Seed scenarios, balances and the manifest: transfers, card payments and a decoy (task 7);
refunds, a purchase to split, subscriptions, a semi-annual bill and large purchases (task 60).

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
import seed_scenarios
from seed_scenarios import SCENARIO_TXN_ID_PREFIX, RefundLink, SplitPart

from budgeter.core.models import AccountType

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SCENARIO_DOC = ROOT / "_docs" / "seed-scenarios.md"

# SHA-256 over every field of every everyday transaction, in output order, recorded from
# the task 6 generator at commit 3a08f43 before task 7 changed any generator code.
EVERYDAY_SHA256 = "454ac045929ec5af8861dba93dde48f29f3c47e234a7e4f92c5c4a463947a02f"
EVERYDAY_COUNT = 2417

TASK_7_SCENARIOS = {
    "card_payment_alex",
    "card_payment_sam",
    "transfer_joint_to_savings",
    "transfer_sam_to_joint",
    "transfer_savings_withdrawal",
    "transfer_decoy",
}
TASK_60_SCENARIOS = {
    "costco_split_purchase",
    "refund_same_month",
    "refund_cross_month",
    "subscription_price_increase",
    "subscription_steady",
    "bill_car_insurance",
    "large_purchase_laptop",
    "large_purchase_furniture",
    "large_purchase_home_repair",
}
SCENARIOS = TASK_7_SCENARIOS | TASK_60_SCENARIOS
TRANSFER_SCENARIOS = TASK_7_SCENARIOS - {"transfer_decoy"}
LARGE_PURCHASES = {
    "large_purchase_laptop",
    "large_purchase_furniture",
    "large_purchase_home_repair",
}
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


def scenario_month(by_id, scenario, txn_id):
    """The month an id must carry: a pair's outgoing leg's, a refund's original's, or else
    the row's own."""
    for pair in scenario.pairs:
        if txn_id in (pair.outgoing, pair.incoming):
            return month_of(by_id[pair.outgoing].date)
    for link in scenario.refunds:
        if txn_id == link.refund:
            return month_of(by_id[link.original].date)
    return month_of(by_id[txn_id].date)


def test_scenario_ids_are_prefixed_named_dated_unique_and_stable(data, by_id, everyday):
    ids = [t.provider_txn_id for t in data.transactions]
    assert len(ids) == len(set(ids))
    assert not [t for t in everyday if t.provider_txn_id.startswith(SCENARIO_TXN_ID_PREFIX)]
    for name, scenario in data.scenarios.items():
        for txn_id in scenario.transaction_ids:
            year, month = scenario_month(by_id, scenario, txn_id)
            leg = "out" if by_id[txn_id].amount < 0 else "in"
            assert txn_id == f"seed-scn-{name.replace('_', '-')}-{year:04d}-{month:02d}-{leg}"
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


# Task 60 scenarios


def rows_of(data, by_id, name):
    return [by_id[i] for i in data.scenarios[name].transaction_ids]


def any_merchant(name):
    return next(
        m for m in (*catalog.MERCHANTS, *catalog.SCENARIO_MERCHANTS) if m.normalized_name == name
    )


def test_every_task_60_row_is_categorized_as_its_merchant_with_a_catalog_variant(data, by_id):
    for name in TASK_60_SCENARIOS:
        for t in rows_of(data, by_id, name):
            assert t.merchant is not None and t.category is not None, t
            merchant = any_merchant(t.merchant)
            assert t.category == merchant.category
            assert t.merchant_raw in merchant.raw_variants


def test_task_60_charges_are_inside_their_merchant_range(data, by_id):
    """Every charge (negative row); refunds are positive and checked below."""
    for name in TASK_60_SCENARIOS:
        for t in rows_of(data, by_id, name):
            if t.amount < 0:
                merchant = any_merchant(t.merchant)
                assert merchant.amount_min <= t.amount <= merchant.amount_max, t


def test_task_60_scenarios_share_no_row_and_have_no_pairs(data):
    seen = Counter()
    for name in TASK_60_SCENARIOS:
        assert data.scenarios[name].pairs == ()
        seen.update(data.scenarios[name].transaction_ids)
    assert set(seen.values()) == {1}


def test_only_the_costco_and_refund_scenarios_have_the_new_fields(data):
    for name, scenario in data.scenarios.items():
        if name not in {"refund_same_month", "refund_cross_month"}:
            assert scenario.refunds == ()
        if name != "costco_split_purchase":
            assert scenario.suggested_split == ()


def test_costco_purchase_and_its_suggested_split(data, by_id):
    scenario = data.scenarios["costco_split_purchase"]
    (t,) = rows_of(data, by_id, "costco_split_purchase")
    assert t.merchant == "Costco"
    assert t.account == catalog.JOINT_CHECKING
    assert t.category == catalog.GROCERIES
    assert Decimal("-500.00") <= t.amount <= Decimal("-400.00")
    parts = scenario.suggested_split
    assert len(parts) == 3
    assert all(isinstance(p, SplitPart) for p in parts)
    assert len({p.category for p in parts}) == 3
    assert {p.category for p in parts} <= {c.name for c in data.categories}
    assert all(p.amount < 0 and p.amount.as_tuple().exponent == -2 for p in parts)
    assert sum(p.amount for p in parts) == t.amount
    with pytest.raises(dataclasses.FrozenInstanceError):
        parts[0].amount = Decimal("0.00")


@pytest.mark.parametrize(
    ("name", "merchant", "card", "same_month"),
    [
        ("refund_same_month", "Amazon", catalog.ALEX_CARD, True),
        ("refund_cross_month", "Target", catalog.SAM_CARD, False),
    ],
)
def test_refund_is_linked_to_its_purchase(data, by_id, name, merchant, card, same_month):
    scenario = data.scenarios[name]
    (link,) = scenario.refunds
    assert isinstance(link, RefundLink)
    assert link.is_transfer is False
    assert set(scenario.transaction_ids) == {link.original, link.refund}
    purchase, refund = by_id[link.original], by_id[link.refund]
    assert purchase.merchant == merchant == refund.merchant
    assert purchase.account == card == refund.account
    assert purchase.category == refund.category
    catalog_merchant = any_merchant(merchant)
    assert catalog_merchant in catalog.MERCHANTS
    assert catalog_merchant.amount_min <= purchase.amount <= catalog_merchant.amount_max
    assert refund.merchant_raw in catalog_merchant.raw_variants
    assert purchase.amount < 0 < refund.amount
    assert refund.date > purchase.date
    if same_month:
        assert refund.amount == -purchase.amount
        assert month_of(refund.date) == month_of(purchase.date)
    else:
        assert refund.amount < -purchase.amount
        year, month = month_of(purchase.date)
        assert month_of(refund.date) == ((year + 1, 1) if month == 12 else (year, month + 1))
    # The refund's id keeps the purchase's month, like task 7's delayed incoming legs.
    assert link.refund == link.original.removesuffix("-out") + "-in"


def monthly_charges(data, by_id, name):
    return sorted(rows_of(data, by_id, name), key=lambda t: t.date)


@pytest.mark.parametrize(
    ("name", "merchant"),
    [("subscription_price_increase", "Netflix"), ("subscription_steady", "Spotify")],
)
def test_subscription_every_month_same_day_same_description(data, by_id, name, merchant):
    charges = monthly_charges(data, by_id, name)
    assert [month_of(t.date) for t in charges] == ALL_MONTHS
    assert len({t.date.day for t in charges}) == 1
    assert len({t.merchant_raw for t in charges}) == 1
    assert {t.account for t in charges} == {catalog.ALEX_CARD}
    assert {t.merchant for t in charges} == {merchant}


def test_subscription_prices(data, by_id):
    netflix = monthly_charges(data, by_id, "subscription_price_increase")
    for t in netflix:
        expected = "-15.49" if month_of(t.date) <= (2025, 3) else "-17.99"
        assert t.amount == Decimal(expected), t
    spotify = monthly_charges(data, by_id, "subscription_steady")
    assert {t.amount for t in spotify} == {Decimal("-11.99")}
    assert netflix[0].date.day != spotify[0].date.day


def test_car_insurance_every_january_and_july_rising_each_january(data, by_id):
    charges = monthly_charges(data, by_id, "bill_car_insurance")
    assert [month_of(t.date) for t in charges] == [
        (year, month) for year in (2023, 2024, 2025, 2026) for month in (1, 7)
    ]
    assert len({t.date.day for t in charges}) == 1
    assert {t.account for t in charges} == {catalog.JOINT_CHECKING}
    assert {t.category for t in charges} == {catalog.INSURANCE}
    by_year = defaultdict(set)
    for t in charges:
        by_year[t.date.year].add(t.amount)
    yearly = [by_year[year] for year in sorted(by_year)]
    assert all(len(amounts) == 1 for amounts in yearly), "same amount in January and July"
    premiums = [-next(iter(amounts)) for amounts in yearly]
    assert premiums == sorted(premiums) and len(set(premiums)) == len(premiums)
    assert all(Decimal("580.00") <= p <= Decimal("700.00") for p in premiums)
    assert premiums[-1] - premiums[0] < Decimal("100.00"), "rises only a little"


@pytest.mark.parametrize(
    ("name", "merchant", "account_id", "about"),
    [
        ("large_purchase_laptop", "Best Buy", catalog.ALEX_CARD, 1900),
        ("large_purchase_furniture", "IKEA", catalog.ALEX_CARD, 2400),
        ("large_purchase_home_repair", catalog.NORTHGATE_REPAIR, catalog.JOINT_CHECKING, 3100),
    ],
)
def test_large_purchase(data, by_id, everyday, name, merchant, account_id, about):
    (t,) = rows_of(data, by_id, name)
    assert (t.merchant, t.account) == (merchant, account_id)
    assert abs(-t.amount - about) <= Decimal("0.05") * about
    largest_everyday = max(-e.amount for e in everyday if e.amount < 0)
    assert -t.amount >= 2 * largest_everyday


def test_laptop_and_furniture_are_in_different_months(data, by_id):
    (laptop,) = rows_of(data, by_id, "large_purchase_laptop")
    (furniture,) = rows_of(data, by_id, "large_purchase_furniture")
    assert month_of(laptop.date) != month_of(furniture.date)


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


def test_savings_covers_the_withdrawal_on_its_day(data, by_id):
    """End of the withdrawal's day, after its outgoing leg, not only at month-end."""
    ((out, _),) = legs(data, by_id, "transfer_savings_withdrawal")
    assert out.date == dt.date(2025, 8, 4)
    assert out.amount == Decimal("-3000.00")
    rows = [t for t in data.transactions if t.account == catalog.JOINT_SAVINGS]
    balance = account(catalog.JOINT_SAVINGS).opening_balance + sum(
        (t.amount for t in rows if t.date <= out.date), Decimal("0.00")
    )
    assert balance >= 0


def test_monthly_transfer_amounts_are_the_documented_ones(data, by_id):
    """The doc shows the amounts in `seed_scenarios`; neither is pinned here."""
    doc = SCENARIO_DOC.read_text()
    for flow in seed_scenarios.MONTHLY_TRANSFERS:
        assert {inc.amount for _, inc in legs(data, by_id, flow.name)} == {flow.amount}
        row = next(line for line in doc.splitlines() if line.startswith(f"| `{flow.name}` |"))
        assert f"${flow.amount:,.2f}" in row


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
    for name, scenario in data.scenarios.items():
        ids = scenario.transaction_ids
        assert ids
        assert len(ids) == len(set(ids))
        assert set(ids) <= set(by_id)
        paired = {i for p in scenario.pairs for i in (p.outgoing, p.incoming)}
        if name in TASK_7_SCENARIOS:
            assert paired == set(ids)
        else:
            assert not scenario.pairs
        for link in scenario.refunds:
            assert {link.original, link.refund} <= set(ids)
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
