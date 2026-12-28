"""Pure generator for the seed household (tasks 6, 7 and 60).

`generate_seed_data()` takes fixed inputs (the catalog and a random seed) and returns plain
Python data. It never touches a database, the clock or the environment, so every call
returns the same output. `seed_writer` saves it; task 8's seed provider reuses it.

Determinism rules (here and in `seed_scenarios`): use only the private `random.Random`
instance, never the module-level `random` functions, the current date or time, or
iteration over sets (whose order depends on PYTHONHASHSEED).
"""

import calendar
import dataclasses
import datetime as dt
import random
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType

import seed_catalog as catalog
from seed_catalog import SeedAccount, SeedCategory, SeedMerchant, SeedTransaction, SeedUser
from seed_scenarios import SeedScenario, build_scenarios

__all__ = ["SeedData", "SeedScenario", "SeedTransaction", "generate_seed_data", "months"]

RANDOM_SEED = 20230101

TXN_ID_PREFIX = "seed-"


@dataclass(frozen=True)
class SeedData:
    """Everything the seed writes. Each user gets exactly one `seed` connection.

    `scenarios` is the manifest of named scenarios (see `seed_scenarios`); it is for tests
    and is never written to the database.
    """

    users: tuple[SeedUser, ...]
    accounts: tuple[SeedAccount, ...]
    categories: tuple[SeedCategory, ...]
    merchants: tuple[SeedMerchant, ...]
    transactions: tuple[SeedTransaction, ...]
    scenarios: Mapping[str, SeedScenario] = field(default_factory=lambda: MappingProxyType({}))


def months(start: dt.date, end: dt.date) -> list[tuple[int, int]]:
    """(year, month) for every calendar month from `start` to `end`, inclusive."""
    result = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        result.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result


def _amount(rng: random.Random, low: Decimal, high: Decimal) -> Decimal:
    """A random amount in [low, high] with two decimal places, drawn from integer cents."""
    cents = rng.randint(int(low * 100), int(high * 100))
    if cents == 0:  # Catalog ranges never include zero; this is only a safety net.
        cents = 1 if high > 0 else -1
    return Decimal(cents).scaleb(-2)


def _clamp_day(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _month_transactions(
    rng: random.Random, year: int, month: int
) -> list[tuple[dt.date, str, Decimal, str, SeedMerchant | None]]:
    """(date, account, amount, merchant_raw, merchant or None) for one month, unsorted."""
    last_day = calendar.monthrange(year, month)[1]
    merchants = {m.normalized_name: m for m in catalog.MERCHANTS}
    by_category: dict[str, list[SeedMerchant]] = {}
    for merchant in catalog.MERCHANTS:
        by_category.setdefault(merchant.category, []).append(merchant)
    accounts = [account for account, _ in catalog.PURCHASE_ACCOUNTS]
    weights = [weight for _, weight in catalog.PURCHASE_ACCOUNTS]

    def random_day() -> dt.date:
        return dt.date(year, month, rng.randint(1, last_day))

    def purchase_account() -> str:
        return rng.choices(accounts, weights)[0]

    rows = []
    for employer, account, days in catalog.PAYCHECKS:
        merchant = merchants[employer]
        for day in days:
            rows.append(
                (
                    _clamp_day(year, month, day),
                    account,
                    _amount(rng, merchant.amount_min, merchant.amount_max),
                    rng.choice(merchant.raw_variants),
                    merchant,
                )
            )

    interest_merchant, interest_account = catalog.INTEREST
    merchant = merchants[interest_merchant]
    rows.append(
        (
            dt.date(year, month, last_day),
            interest_account,
            _amount(rng, merchant.amount_min, merchant.amount_max),
            rng.choice(merchant.raw_variants),
            merchant,
        )
    )

    for category, low, high in catalog.MONTHLY_PURCHASES:
        for _ in range(rng.randint(low, high)):
            merchant = rng.choice(by_category[category])
            rows.append(
                (
                    random_day(),
                    purchase_account(),
                    _amount(rng, merchant.amount_min, merchant.amount_max),
                    rng.choice(merchant.raw_variants),
                    merchant,
                )
            )

    # Uncategorized: alternate between a known merchant's raw variant (task 29 can find
    # similar categorized transactions) and a description no merchant matches.
    spending = [m for m in catalog.MERCHANTS if m.amount_max < 0]
    for i in range(rng.randint(*catalog.MONTHLY_UNCATEGORIZED)):
        if i % 2 == 0:
            known = rng.choice(spending)
            raw = rng.choice(known.raw_variants)
            amount = _amount(rng, known.amount_min, known.amount_max)
        else:
            raw = rng.choice(catalog.UNKNOWN_MERCHANTS)
            amount = _amount(rng, catalog.UNKNOWN_AMOUNT_MIN, catalog.UNKNOWN_AMOUNT_MAX)
        rows.append((random_day(), purchase_account(), amount, raw, None))

    return rows


def generate_seed_data(random_seed: int = RANDOM_SEED) -> SeedData:
    """Build the whole seed household from the catalog. Pure: same input, same output.

    Everyday transactions come first, in the order task 6 produced them; scenario
    transactions (`seed-scn-` ids) follow. Each account's `balance` is its opening balance
    plus all of its transactions.
    """
    everyday = _everyday_transactions(random_seed)
    month_list = months(catalog.START_DATE, catalog.END_DATE)
    scenario_rows, scenarios = build_scenarios(everyday, month_list)
    transactions = everyday + scenario_rows
    totals: dict[str, Decimal] = {}
    for t in transactions:
        totals[t.account] = totals.get(t.account, Decimal("0.00")) + t.amount
    accounts = tuple(
        dataclasses.replace(
            a, balance=a.opening_balance + totals.get(a.provider_account_id, Decimal("0.00"))
        )
        for a in catalog.ACCOUNTS
    )
    return SeedData(
        users=catalog.USERS,
        accounts=accounts,
        categories=catalog.CATEGORIES,
        merchants=catalog.MERCHANTS + catalog.SCENARIO_MERCHANTS,
        transactions=transactions,
        scenarios=scenarios,
    )


def _everyday_transactions(random_seed: int) -> tuple[SeedTransaction, ...]:
    """Task 6's transactions. Unchanged since then: a unit test pins their SHA-256."""
    rng = random.Random(random_seed)
    transactions = []
    for year, month in months(catalog.START_DATE, catalog.END_DATE):
        rows = _month_transactions(rng, year, month)
        # Stable sort by date keeps generation order for equal dates, so ids are stable.
        rows.sort(key=lambda row: row[0])
        for seq, (date, account, amount, raw, merchant) in enumerate(rows, start=1):
            transactions.append(
                SeedTransaction(
                    provider_txn_id=f"{TXN_ID_PREFIX}{year:04d}-{month:02d}-{seq:04d}",
                    account=account,
                    date=date,
                    amount=amount,
                    merchant_raw=raw,
                    merchant=merchant.normalized_name if merchant else None,
                    category=merchant.category if merchant else None,
                )
            )
    return tuple(transactions)
