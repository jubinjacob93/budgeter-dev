"""Constants for the synthetic seed household (tasks 6, 7 and 60).

Everything here is made up. Store and chain names are real brands used only as merchant
names; people, employers and the bank are invented. Task 13 replaces `CATEGORIES` (and the
merchants' categories) with the real starting list, here in one place.

Sign convention (plan § 6): negative means money leaves the account, positive means it
comes in. Amount ranges and balances below follow it. Transfers, card payments and the
other named scenarios (tasks 7 and 60) are defined in `seed_scenarios`; the merchants only
those scenarios use are in `SCENARIO_MERCHANTS`.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from budgeter.core.models import AccountType, OwnerTag

# Fixed date range, inclusive: 46 calendar months, independent of the day the seed runs.
START_DATE = dt.date(2023, 1, 1)
END_DATE = dt.date(2026, 10, 31)

# Not a real password hash: nothing can verify a password against it, so seed users
# cannot log in. Task 16 decides how seed users get a password.
PLACEHOLDER_PASSWORD_HASH = "!seed-user-no-login"

CURRENCY = "USD"


@dataclass(frozen=True)
class SeedUser:
    email: str
    password_hash: str


@dataclass(frozen=True)
class SeedAccount:
    """An account under `user_email`'s one `seed` connection.

    `opening_balance` is the balance on 2022-12-31, before the first seed transaction.
    `balance` is None in the catalog; the generator sets it to the opening balance plus
    every seed transaction on the account.
    """

    user_email: str
    provider_account_id: str
    name: str
    type: AccountType
    owner_tag: OwnerTag
    opening_balance: Decimal
    balance: Decimal | None = None
    currency: str = CURRENCY


@dataclass(frozen=True)
class SeedCategory:
    name: str
    group_name: str


@dataclass(frozen=True)
class SeedMerchant:
    """A merchant, its one category and the raw descriptions a provider would send for it.

    `amount_min` / `amount_max` are signed and inclusive; every generated amount for this
    merchant falls inside them.
    """

    normalized_name: str
    category: str
    raw_variants: tuple[str, ...]
    amount_min: Decimal
    amount_max: Decimal


@dataclass(frozen=True)
class SeedTransaction:
    """One transaction. `merchant` and `category` are both None when uncategorized."""

    provider_txn_id: str
    account: str  # the account's provider_account_id
    date: dt.date
    amount: Decimal
    merchant_raw: str
    merchant: str | None  # normalized_name
    category: str | None  # category name


ALEX = "alex@seed.budgeter.test"
SAM = "sam@seed.budgeter.test"

USERS = (
    SeedUser(email=ALEX, password_hash=PLACEHOLDER_PASSWORD_HASH),
    SeedUser(email=SAM, password_hash=PLACEHOLDER_PASSWORD_HASH),
)

JOINT_CHECKING = "seed-joint-checking"
JOINT_SAVINGS = "seed-joint-savings"
ALEX_CARD = "seed-alex-credit-card"
ALEX_BROKERAGE = "seed-alex-brokerage"
SAM_CHECKING = "seed-sam-checking"
SAM_CARD = "seed-sam-credit-card"

# Joint accounts sit under the first user's connection. The amounts are opening balances
# as of 2022-12-31 (credit cards negative: money owed); the generated `balance` adds every
# seed transaction. They are tuned with the transfer amounts in `seed_scenarios` so that
# checking and savings never end a month below zero, checking never ends one above
# $25,000, and cards never end one above zero.
ACCOUNTS = (
    SeedAccount(
        ALEX,
        JOINT_CHECKING,
        "Joint Checking",
        AccountType.CHECKING,
        OwnerTag.JOINT,
        Decimal("8412.37"),
    ),
    SeedAccount(
        ALEX,
        JOINT_SAVINGS,
        "Joint Savings",
        AccountType.SAVINGS,
        OwnerTag.JOINT,
        Decimal("24850.00"),
    ),
    SeedAccount(
        ALEX,
        ALEX_CARD,
        "Alex's Credit Card",
        AccountType.CREDIT_CARD,
        OwnerTag.MINE,
        Decimal("-1236.48"),
    ),
    SeedAccount(
        ALEX,
        ALEX_BROKERAGE,
        "Alex's Brokerage",
        AccountType.BROKERAGE,
        OwnerTag.MINE,
        Decimal("48920.15"),
    ),
    SeedAccount(
        SAM,
        SAM_CHECKING,
        "Sam's Checking",
        AccountType.CHECKING,
        OwnerTag.MINE,
        Decimal("3105.62"),
    ),
    SeedAccount(
        SAM,
        SAM_CARD,
        "Sam's Credit Card",
        AccountType.CREDIT_CARD,
        OwnerTag.MINE,
        Decimal("-642.19"),
    ),
)

# Where purchases go, with relative weights: both cards and both checking accounts.
PURCHASE_ACCOUNTS = (
    (ALEX_CARD, 40),
    (SAM_CARD, 30),
    (JOINT_CHECKING, 20),
    (SAM_CHECKING, 10),
)

# Category names the generator and tests refer to.
GROCERIES = "Groceries"
RESTAURANTS = "Restaurants"
COFFEE = "Coffee Shops"
GAS = "Gas"
RIDESHARE = "Rideshare"
SHOPPING = "Shopping"
HOME_IMPROVEMENT = "Home Improvement"
PHARMACY = "Pharmacy"
ENTERTAINMENT = "Entertainment"
PAYCHECK = "Paycheck"
SAVINGS_INTEREST = "Savings Interest"
SUBSCRIPTIONS = "Subscriptions"
INSURANCE = "Insurance"

# Temporary list; task 13 replaces it. The everyday generator never iterates this tuple,
# so adding a category here (task 60: Subscriptions, Insurance) changes no everyday row.
CATEGORIES = (
    SeedCategory(GROCERIES, "Food & Dining"),
    SeedCategory(RESTAURANTS, "Food & Dining"),
    SeedCategory(COFFEE, "Food & Dining"),
    SeedCategory(GAS, "Auto & Transport"),
    SeedCategory(RIDESHARE, "Auto & Transport"),
    SeedCategory(SHOPPING, "Shopping"),
    SeedCategory(HOME_IMPROVEMENT, "Home"),
    SeedCategory(PHARMACY, "Health"),
    SeedCategory(ENTERTAINMENT, "Entertainment"),
    SeedCategory(PAYCHECK, "Income"),
    SeedCategory(SAVINGS_INTEREST, "Income"),
    SeedCategory(SUBSCRIPTIONS, "Bills & Utilities"),
    SeedCategory(INSURANCE, "Bills & Utilities"),
)

# How many categorized purchases each spending category gets per month (inclusive).
# The minimum of 1 guarantees every month has groceries, dining, gas and shopping.
MONTHLY_PURCHASES = (
    (GROCERIES, 8, 12),
    (RESTAURANTS, 6, 10),
    (COFFEE, 8, 14),
    (GAS, 3, 6),
    (RIDESHARE, 0, 3),
    (SHOPPING, 4, 8),
    (HOME_IMPROVEMENT, 0, 2),
    (PHARMACY, 0, 2),
    (ENTERTAINMENT, 0, 2),
)

# Uncategorized transactions per month (inclusive), roughly 3-6% of the total.
MONTHLY_UNCATEGORIZED = (1, 4)


def _m(name, category, variants, low, high):
    return SeedMerchant(name, category, tuple(variants), Decimal(low), Decimal(high))


NORTHWIND = "Northwind Analytics"
LARKSPUR = "Larkspur Health"
EVERGREEN = "Evergreen Bank"

# Raw variants mix the kinds of noise the normalizer (task 12) and merchant search
# (task 28) must handle: store or terminal numbers, processor prefixes (SQ *, TST*, POS),
# a trailing city and state, and changes of case or punctuation.
MERCHANTS = (
    _m(
        "Safeway",
        GROCERIES,
        ["SAFEWAY #1234 SEATTLE WA", "SAFEWAY STORE 0567", "Safeway", "POS SAFEWAY 1234"],
        "-185.00",
        "-18.00",
    ),
    _m(
        "Trader Joe's",
        GROCERIES,
        ["TRADER JOE'S #552 QPS", "TRADER JOES 552 SEATTLE WA", "Trader Joes"],
        "-140.00",
        "-15.00",
    ),
    _m(
        "Whole Foods Market",
        GROCERIES,
        ["WHOLEFDS SLU 10260", "WHOLE FOODS MARKET #10260 SEATTLE WA", "Whole Foods Mkt"],
        "-160.00",
        "-12.00",
    ),
    _m(
        "QFC",
        GROCERIES,
        ["QFC #5843 SEATTLE WA", "Q.F.C. 5843", "POS QFC 05843"],
        "-120.00",
        "-8.00",
    ),
    _m(
        "Chipotle",
        RESTAURANTS,
        ["CHIPOTLE 1872", "CHIPOTLE ONLINE", "Chipotle Mexican Grill SEATTLE WA"],
        "-38.00",
        "-11.00",
    ),
    _m(
        "Pho Saigon Kitchen",
        RESTAURANTS,
        ["TST* PHO SAIGON KITCHEN", "TST*PHO SAIGON KITCHEN SEATTLE WA", "Pho Saigon Kitchen"],
        "-64.00",
        "-14.00",
    ),
    _m(
        "Panera Bread",
        RESTAURANTS,
        ["PANERA BREAD #601234", "PANERA BREAD 601234 BELLEVUE WA", "Panera-Bread"],
        "-42.00",
        "-9.00",
    ),
    _m(
        "Blue Heron Coffee",
        COFFEE,
        ["SQ *BLUE HERON COFFEE", "SQ *BLUE HERON COFFEE SEATTLE WA", "Blue Heron Coffee Co."],
        "-14.50",
        "-3.25",
    ),
    _m(
        "Starbucks",
        COFFEE,
        ["STARBUCKS STORE 08812", "STARBUCKS #08812 SEATTLE WA", "Starbucks Coffee"],
        "-16.00",
        "-3.45",
    ),
    _m(
        "Shell",
        GAS,
        ["SHELL OIL 57444212", "SHELL SERVICE STATION SEATTLE WA", "POS SHELL #5744"],
        "-82.00",
        "-28.00",
    ),
    _m(
        "Chevron",
        GAS,
        ["CHEVRON 0091234", "CHEVRON #0091234 RENTON WA", "Chevron"],
        "-88.00",
        "-25.00",
    ),
    _m(
        "Arco",
        GAS,
        ["ARCO #82211 AMPM", "ARCO 82211 TACOMA WA", "A.R.C.O. AMPM"],
        "-75.00",
        "-22.00",
    ),
    _m(
        "Uber",
        RIDESHARE,
        ["UBER *TRIP", "UBER   *TRIP HELP.UBER.COM CA", "Uber Trip"],
        "-48.00",
        "-8.00",
    ),
    _m(
        "Amazon",
        SHOPPING,
        ["AMAZON.COM*2K4L19 AMZN.COM/BILL WA", "AMAZON MKTPL*RT5Q8", "Amazon.com"],
        "-210.00",
        "-6.00",
    ),
    _m(
        "Target",
        SHOPPING,
        ["TARGET 00012345", "TARGET #1234 SEATTLE WA", "Target.com"],
        "-175.00",
        "-7.00",
    ),
    _m(
        "REI",
        SHOPPING,
        ["REI #11 SEATTLE WA", "REI.COM 800-426-4840", "R.E.I. Co-op"],
        "-260.00",
        "-15.00",
    ),
    _m(
        "Home Depot",
        HOME_IMPROVEMENT,
        ["THE HOME DEPOT #4702", "HOME DEPOT 4702 SEATTLE WA", "The Home Depot"],
        "-320.00",
        "-9.00",
    ),
    _m(
        "Walgreens",
        PHARMACY,
        ["WALGREENS #3389", "WALGREENS 3389 SEATTLE WA", "POS WALGREENS STORE 3389"],
        "-65.00",
        "-4.00",
    ),
    _m(
        "AMC Theatres",
        ENTERTAINMENT,
        ["AMC 2220 ONLINE", "AMC PACIFIC PLACE 11 SEATTLE WA", "AMC Theatres"],
        "-58.00",
        "-12.00",
    ),
    _m(
        NORTHWIND,
        PAYCHECK,
        ["NORTHWIND ANALYTICS PAYROLL", "NORTHWIND ANALYTI DIR DEP 0042", "Northwind Analytics"],
        "2850.00",
        "3050.00",
    ),
    _m(
        LARKSPUR,
        PAYCHECK,
        ["LARKSPUR HEALTH PAYROLL PPD", "LARKSPUR HLTH DIR DEP 7781", "Larkspur Health Inc."],
        "2210.00",
        "2390.00",
    ),
    _m(
        EVERGREEN,
        SAVINGS_INTEREST,
        ["EVERGREEN BANK INTEREST PAYMENT", "Interest Paid - EVERGREEN BANK"],
        "8.00",
        "42.00",
    ),
)

COSTCO = "Costco"
NETFLIX = "Netflix"
SPOTIFY = "Spotify"
CASCADE_MUTUAL = "Cascade Mutual Insurance"
BEST_BUY = "Best Buy"
IKEA = "IKEA"
NORTHGATE_REPAIR = "Northgate Home Repair"

# Merchants that appear only in task 60's scenario rows (`seed_scenarios`). They are kept
# out of `MERCHANTS` on purpose: the everyday generator draws from `MERCHANTS`, so adding a
# merchant there would change the random stream and every everyday row. `SeedData.merchants`
# holds both tuples. The insurer and the contractor are invented.
SCENARIO_MERCHANTS = (
    _m(
        COSTCO,
        GROCERIES,
        ["COSTCO WHSE #0110 SEATTLE WA", "COSTCO WHOLESALE 0110", "Costco Whse"],
        "-550.00",
        "-350.00",
    ),
    _m(
        NETFLIX,
        SUBSCRIPTIONS,
        ["NETFLIX.COM LOS GATOS CA", "NETFLIX.COM", "Netflix"],
        "-20.00",
        "-15.00",
    ),
    _m(
        SPOTIFY,
        SUBSCRIPTIONS,
        ["SPOTIFY USA", "SPOTIFY P1A2B3C4D5 NEW YORK NY", "Spotify"],
        "-15.00",
        "-10.00",
    ),
    _m(
        CASCADE_MUTUAL,
        INSURANCE,
        ["CASCADE MUTUAL INS PREM 88213", "CASCADE MUTUAL INSURANCE AUTOPAY"],
        "-700.00",
        "-580.00",
    ),
    _m(
        BEST_BUY,
        SHOPPING,
        ["BEST BUY #00412 SEATTLE WA", "BESTBUY.COM 00412", "Best Buy"],
        "-2200.00",
        "-1600.00",
    ),
    _m(
        IKEA,
        HOME_IMPROVEMENT,
        ["IKEA #0410 RENTON WA", "IKEA.COM US ONLINE", "Ikea"],
        "-2800.00",
        "-2000.00",
    ),
    _m(
        NORTHGATE_REPAIR,
        HOME_IMPROVEMENT,
        ["NORTHGATE HOME REPAIR LLC", "SQ *NORTHGATE HOME REPAIR SEATTLE WA"],
        "-3500.00",
        "-2700.00",
    ),
)

# Paychecks: (employer merchant, destination account, days of the month). Day 31 means
# the last day of the month.
PAYCHECKS = (
    (NORTHWIND, JOINT_CHECKING, (1, 15)),
    (LARKSPUR, SAM_CHECKING, (15, 31)),
)

# Monthly savings interest, deposited on the last day of the month.
INTEREST = (EVERGREEN, JOINT_SAVINGS)

# Descriptions no catalog merchant matches; used only for uncategorized transactions.
UNKNOWN_MERCHANTS = (
    "SQ *GREENLAKE FARMSTAND",
    "PAYPAL *KTCRAFTS 4029357733",
    "POS DEBIT 4471 TERMINAL 02",
    "TST* THE CORNER TAP SEATTLE WA",
    "CHECKCARD 0315 MISC PURCHASE",
    "VENMO *J PARK",
)
UNKNOWN_AMOUNT_MIN = Decimal("-120.00")
UNKNOWN_AMOUNT_MAX = Decimal("-3.00")
