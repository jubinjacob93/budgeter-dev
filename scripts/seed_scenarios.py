"""Named seed scenarios: card payments, transfers and a transfer decoy (task 7); refunds,
a purchase to split, subscriptions, a semi-annual bill and large purchases (task 60).

Each scenario adds transactions beside the everyday ones from `seed_generator` and is
listed in the manifest (`SeedData.scenarios`), so tests can look up a known answer by
name instead of hard-coding ids. `_docs/seed-scenarios.md` documents every scenario.

Scenario rows never use the everyday random stream: amounts and dates are fixed here, or
computed from the everyday rows (card payments). There is no randomness in this module,
so adding or changing a scenario never changes an everyday transaction.

Every scenario transaction id is `seed-scn-<scenario name with hyphens>-<YYYY-MM>-<leg>`,
where the month is the scenario's month (the outgoing leg's) and `leg` is `out` or `in`.
A charge is `out`; a refund is `in` and keeps its original purchase's month.
"""

import calendar
import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

import seed_catalog as catalog
from seed_catalog import SeedTransaction

SCENARIO_TXN_ID_PREFIX = "seed-scn-"


@dataclass(frozen=True)
class ScenarioPair:
    """Two legs that look like one movement of money: (outgoing id, incoming id).

    `is_transfer` is the expected answer for transfer detection (task 14).
    """

    outgoing: str  # provider_txn_id of the negative leg
    incoming: str  # provider_txn_id of the positive leg
    is_transfer: bool


@dataclass(frozen=True)
class RefundLink:
    """A refund and the purchase it refunds.

    Not a `ScenarioPair`: a partial refund is not equal and opposite to its purchase, and
    both rows are on the same account. `is_transfer` is the expected answer for transfer
    detection (task 14): always False.
    """

    original: str  # provider_txn_id of the purchase
    refund: str  # provider_txn_id of the refund
    is_transfer: bool


@dataclass(frozen=True)
class SplitPart:
    """One part of a suggested split (task 49): a category name and a negative amount."""

    category: str
    amount: Decimal


@dataclass(frozen=True)
class SeedScenario:
    name: str
    description: str
    transaction_ids: tuple[str, ...]
    pairs: tuple[ScenarioPair, ...]
    refunds: tuple[RefundLink, ...] = ()
    suggested_split: tuple[SplitPart, ...] = ()


CARD_PAYMENT_ALEX = "card_payment_alex"
CARD_PAYMENT_SAM = "card_payment_sam"
TRANSFER_JOINT_TO_SAVINGS = "transfer_joint_to_savings"
TRANSFER_SAM_TO_JOINT = "transfer_sam_to_joint"
TRANSFER_SAVINGS_WITHDRAWAL = "transfer_savings_withdrawal"
TRANSFER_DECOY = "transfer_decoy"
COSTCO_SPLIT_PURCHASE = "costco_split_purchase"
REFUND_SAME_MONTH = "refund_same_month"
REFUND_CROSS_MONTH = "refund_cross_month"
SUBSCRIPTION_PRICE_INCREASE = "subscription_price_increase"
SUBSCRIPTION_STEADY = "subscription_steady"
BILL_CAR_INSURANCE = "bill_car_insurance"
LARGE_PURCHASE_LAPTOP = "large_purchase_laptop"
LARGE_PURCHASE_FURNITURE = "large_purchase_furniture"
LARGE_PURCHASE_HOME_REPAIR = "large_purchase_home_repair"

# Invented last four digits, as banks print them in transfer descriptions.
_LAST4 = {
    catalog.JOINT_CHECKING: "1180",
    catalog.JOINT_SAVINGS: "4821",
    catalog.SAM_CHECKING: "2207",
    catalog.ALEX_CARD: "7713",
    catalog.SAM_CARD: "3349",
}


@dataclass(frozen=True)
class _Flow:
    """Money moved between two household accounts; `amount` is None for card payments."""

    name: str
    description: str
    from_account: str
    to_account: str
    out_raw: str
    in_raw: str
    day: int  # day of the month; clamped to the month's last day
    amount: Decimal | None = None


# Paid on the 15th, in full: the card's net total for the previous month (see
# `_card_payments`). Joint Checking pays the first user's card; the second user pays theirs.
CARD_PAYMENTS = (
    _Flow(
        CARD_PAYMENT_ALEX,
        "Joint Checking pays Alex's credit card in full every month",
        catalog.JOINT_CHECKING,
        catalog.ALEX_CARD,
        f"AUTOPAY PAYMENT CARD ...{_LAST4[catalog.ALEX_CARD]}",
        "PAYMENT - THANK YOU",
        15,
    ),
    _Flow(
        CARD_PAYMENT_SAM,
        "Sam's Checking pays Sam's credit card in full every month",
        catalog.SAM_CHECKING,
        catalog.SAM_CARD,
        f"ONLINE PAYMENT TO CARD ...{_LAST4[catalog.SAM_CARD]}",
        "AUTOPAY PAYMENT",
        15,
    ),
)

# Fixed monthly transfers (Joint Checking to Savings retuned from $7,800 to $7,500 in task
# 60, for its new charges). With the catalog's opening balances these keep every month-end
# balance in range (see the comment on `catalog.ACCOUNTS`).
MONTHLY_TRANSFERS = (
    _Flow(
        TRANSFER_JOINT_TO_SAVINGS,
        "A fixed monthly transfer from Joint Checking to Joint Savings",
        catalog.JOINT_CHECKING,
        catalog.JOINT_SAVINGS,
        f"ONLINE TRANSFER TO SAV ...{_LAST4[catalog.JOINT_SAVINGS]}",
        f"ONLINE TRANSFER FROM CHK ...{_LAST4[catalog.JOINT_CHECKING]}",
        20,
        Decimal("7500.00"),
    ),
    _Flow(
        TRANSFER_SAM_TO_JOINT,
        "A fixed monthly transfer from Sam's Checking to Joint Checking, across connections",
        catalog.SAM_CHECKING,
        catalog.JOINT_CHECKING,
        f"ONLINE TRANSFER TO CHK ...{_LAST4[catalog.JOINT_CHECKING]}",
        f"ONLINE TRANSFER FROM CHK ...{_LAST4[catalog.SAM_CHECKING]}",
        16,
        Decimal("3500.00"),
    ),
)

# One withdrawal from savings, in a fixed month.
SAVINGS_WITHDRAWAL = _Flow(
    TRANSFER_SAVINGS_WITHDRAWAL,
    "One round-amount transfer from Joint Savings back to Joint Checking",
    catalog.JOINT_SAVINGS,
    catalog.JOINT_CHECKING,
    f"ONLINE TRANSFER TO CHK ...{_LAST4[catalog.JOINT_CHECKING]}",
    f"ONLINE TRANSFER FROM SAV ...{_LAST4[catalog.JOINT_SAVINGS]}",
    4,
    Decimal("3000.00"),
)
SAVINGS_WITHDRAWAL_MONTH = (2025, 8)

# Pairs whose incoming leg posts later than the outgoing one: (scenario, month) ->
# (outgoing date, incoming date). Every other pair posts both legs on the same day.
DELAYED_LEGS = {
    (CARD_PAYMENT_ALEX, (2023, 9)): (dt.date(2023, 9, 15), dt.date(2023, 9, 17)),
    (TRANSFER_JOINT_TO_SAVINGS, (2024, 6)): (dt.date(2024, 6, 30), dt.date(2024, 7, 1)),
    (TRANSFER_SAM_TO_JOINT, (2025, 3)): (dt.date(2025, 3, 16), dt.date(2025, 3, 19)),
    (CARD_PAYMENT_SAM, (2026, 2)): (dt.date(2026, 2, 15), dt.date(2026, 2, 16)),
}

# Not a transfer: an ordinary purchase, then a deposit of the same amount on another
# household account a day later.
DECOY_MERCHANT = "REI"
DECOY_RAW = "REI #11 SEATTLE WA"
DECOY_AMOUNT = Decimal("186.40")
DECOY_PURCHASE_ACCOUNT = catalog.SAM_CHECKING
DECOY_PURCHASE_DATE = dt.date(2025, 5, 9)
DECOY_DEPOSIT_ACCOUNT = catalog.JOINT_CHECKING
DECOY_DEPOSIT_RAW = "MOBILE DEPOSIT REF 0042"
DECOY_DESCRIPTION = (
    "A purchase on Sam's Checking and a same-amount deposit to Joint Checking a day later: "
    "looks like a transfer, is not one"
)


# Task 60. Every date and amount is a fixed constant, chosen before the transfer retune and
# never tuned to fix balances. `_docs/seed-scenarios.md` lists them all.


@dataclass(frozen=True)
class _Charge:
    """One fixed purchase or bill: a merchant's charge on an account."""

    account: str
    date: dt.date
    amount: Decimal  # negative
    merchant: str  # normalized_name
    raw: str  # one of the merchant's catalog raw variants


@dataclass(frozen=True)
class _OneOff:
    name: str
    description: str
    charge: _Charge


@dataclass(frozen=True)
class _Refund:
    name: str
    description: str
    purchase: _Charge
    refund_date: dt.date
    refund_amount: Decimal  # positive
    refund_raw: str


@dataclass(frozen=True)
class _Recurring:
    """A charge from one merchant on the same day of the month, every month it is due.

    `amount` is the subscription price; from `first_price_month` on it is `new_amount`.
    A bill with its own amount per charge (the car insurance) leaves all three unset.
    """

    name: str
    description: str
    account: str
    merchant: str
    raw: str
    day: int
    amount: Decimal | None = None
    first_price_month: tuple[int, int] | None = None  # from this month on, `new_amount`
    new_amount: Decimal | None = None


COSTCO_PURCHASE = _OneOff(
    COSTCO_SPLIT_PURCHASE,
    "One large Costco run on Joint Checking, with a suggested three-way split",
    _Charge(
        catalog.JOINT_CHECKING,
        dt.date(2024, 11, 23),
        Decimal("-462.37"),
        catalog.COSTCO,
        "COSTCO WHSE #0110 SEATTLE WA",
    ),
)
# Sums exactly to the Costco amount; each part is negative, like its parent (plan § 6).
COSTCO_SPLIT = (
    SplitPart(catalog.GROCERIES, Decimal("-301.55")),
    SplitPart(catalog.SHOPPING, Decimal("-112.40")),
    SplitPart(catalog.PHARMACY, Decimal("-48.42")),
)

REFUNDS = (
    _Refund(
        REFUND_SAME_MONTH,
        "An Amazon purchase on Alex's Credit Card, refunded in full later the same month",
        _Charge(
            catalog.ALEX_CARD,
            dt.date(2024, 3, 5),
            Decimal("-149.99"),
            "Amazon",
            "AMAZON.COM*2K4L19 AMZN.COM/BILL WA",
        ),
        dt.date(2024, 3, 19),
        Decimal("149.99"),
        "Amazon.com",
    ),
    _Refund(
        REFUND_CROSS_MONTH,
        "A Target purchase on Sam's Credit Card, partly refunded the following month",
        _Charge(
            catalog.SAM_CARD,
            dt.date(2025, 9, 27),
            Decimal("-164.80"),
            "Target",
            "TARGET #1234 SEATTLE WA",
        ),
        dt.date(2025, 10, 6),
        Decimal("42.50"),
        "TARGET 00012345",
    ),
)

SUBSCRIPTIONS = (
    _Recurring(
        SUBSCRIPTION_PRICE_INCREASE,
        "A monthly Netflix charge on Alex's Credit Card that rises from $15.49 to $17.99",
        catalog.ALEX_CARD,
        catalog.NETFLIX,
        "NETFLIX.COM",
        7,
        Decimal("-15.49"),
        (2025, 4),
        Decimal("-17.99"),
    ),
    _Recurring(
        SUBSCRIPTION_STEADY,
        "A monthly Spotify charge of $11.99 on Alex's Credit Card",
        catalog.ALEX_CARD,
        catalog.SPOTIFY,
        "SPOTIFY USA",
        22,
        Decimal("-11.99"),
    ),
)

# Charged every January and July; the premium rises a little each January.
CAR_INSURANCE = _Recurring(
    BILL_CAR_INSURANCE,
    "A semi-annual car-insurance bill on Joint Checking, rising a little each January",
    catalog.JOINT_CHECKING,
    catalog.CASCADE_MUTUAL,
    "CASCADE MUTUAL INS PREM 88213",
    12,
)
CAR_INSURANCE_MONTHS = (1, 7)
CAR_INSURANCE_PREMIUMS = {
    2023: Decimal("-612.40"),
    2024: Decimal("-628.80"),
    2025: Decimal("-641.30"),
    2026: Decimal("-659.10"),
}

LARGE_PURCHASES = (
    _OneOff(
        LARGE_PURCHASE_LAPTOP,
        "A one-off laptop from Best Buy on Alex's Credit Card",
        _Charge(
            catalog.ALEX_CARD,
            dt.date(2024, 8, 24),
            Decimal("-1899.99"),
            catalog.BEST_BUY,
            "BEST BUY #00412 SEATTLE WA",
        ),
    ),
    _OneOff(
        LARGE_PURCHASE_FURNITURE,
        "One-off furniture from IKEA on Alex's Credit Card",
        _Charge(
            catalog.ALEX_CARD,
            dt.date(2025, 2, 15),
            Decimal("-2389.45"),
            catalog.IKEA,
            "IKEA #0410 RENTON WA",
        ),
    ),
    _OneOff(
        LARGE_PURCHASE_HOME_REPAIR,
        "A one-off home repair by a local contractor, paid from Joint Checking",
        _Charge(
            catalog.JOINT_CHECKING,
            dt.date(2025, 6, 10),
            Decimal("-3125.00"),
            catalog.NORTHGATE_REPAIR,
            "NORTHGATE HOME REPAIR LLC",
        ),
    ),
)


def txn_id(scenario: str, year: int, month: int, leg: str) -> str:
    return f"{SCENARIO_TXN_ID_PREFIX}{scenario.replace('_', '-')}-{year:04d}-{month:02d}-{leg}"


def _clamp_day(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


class _Builder:
    """Collects scenario rows and their manifest entries."""

    def __init__(self) -> None:
        self.rows: list[SeedTransaction] = []
        self.ids: dict[str, list[str]] = {}
        self.pairs: dict[str, list[ScenarioPair]] = {}
        self.refunds: dict[str, list[RefundLink]] = {}

    def add_row(self, name: str, row: SeedTransaction) -> None:
        self.rows.append(row)
        self.ids.setdefault(name, []).append(row.provider_txn_id)

    def add_charge(self, name: str, charge: _Charge, month: tuple[int, int]) -> SeedTransaction:
        """The `out` row of `charge` in `month`, categorized as its merchant."""
        merchant = _merchant(charge.merchant)
        row = SeedTransaction(
            txn_id(name, *month, "out"),
            charge.account,
            charge.date,
            charge.amount,
            charge.raw,
            merchant.normalized_name,
            merchant.category,
        )
        self.add_row(name, row)
        return row

    def add_pair(
        self,
        name: str,
        outgoing: SeedTransaction,
        incoming: SeedTransaction,
        is_transfer: bool,
    ) -> None:
        self.rows += [outgoing, incoming]
        self.ids.setdefault(name, []).extend([outgoing.provider_txn_id, incoming.provider_txn_id])
        self.pairs.setdefault(name, []).append(
            ScenarioPair(outgoing.provider_txn_id, incoming.provider_txn_id, is_transfer)
        )

    def add_flow(self, flow: _Flow, month: tuple[int, int], amount: Decimal) -> None:
        """Both legs of `flow` in `month`; `amount` is positive."""
        year, mon = month
        out_date, in_date = DELAYED_LEGS.get(
            (flow.name, month), (_clamp_day(year, mon, flow.day),) * 2
        )
        outgoing = SeedTransaction(
            txn_id(flow.name, year, mon, "out"),
            flow.from_account,
            out_date,
            -amount,
            flow.out_raw,
            None,
            None,
        )
        incoming = SeedTransaction(
            txn_id(flow.name, year, mon, "in"),
            flow.to_account,
            in_date,
            amount,
            flow.in_raw,
            None,
            None,
        )
        self.add_pair(flow.name, outgoing, incoming, is_transfer=True)


def _card_payments(
    builder: _Builder,
    flow: _Flow,
    months: Sequence[tuple[int, int]],
    other_rows: Sequence[SeedTransaction],
) -> None:
    """Pay `flow.to_account` (a card) in full every month.

    The payment in month M is minus the card's net total for M-1, over every card row
    except card payments. The first month pays the opening balance. No payment follows a
    month whose net total is zero or positive.
    """
    card = next(a for a in catalog.ACCOUNTS if a.provider_account_id == flow.to_account)
    net: dict[tuple[int, int], Decimal] = {}
    for t in other_rows:
        if t.account == flow.to_account:
            key = (t.date.year, t.date.month)
            net[key] = net.get(key, Decimal("0.00")) + t.amount
    for i, month in enumerate(months):
        owed = card.opening_balance if i == 0 else net.get(months[i - 1], Decimal("0.00"))
        if owed < 0:
            builder.add_flow(flow, month, -owed)


def _merchant(name: str) -> catalog.SeedMerchant:
    return next(
        m for m in (*catalog.MERCHANTS, *catalog.SCENARIO_MERCHANTS) if m.normalized_name == name
    )


def _month(date: dt.date) -> tuple[int, int]:
    return (date.year, date.month)


def _refund(builder: _Builder, refund: _Refund) -> None:
    """The purchase (`out`) and its refund (`in`, with the purchase's month in its id)."""
    month = _month(refund.purchase.date)
    purchase = builder.add_charge(refund.name, refund.purchase, month)
    row = SeedTransaction(
        txn_id(refund.name, *month, "in"),
        purchase.account,
        refund.refund_date,
        refund.refund_amount,
        refund.refund_raw,
        purchase.merchant,
        purchase.category,
    )
    builder.add_row(refund.name, row)
    builder.refunds.setdefault(refund.name, []).append(
        RefundLink(purchase.provider_txn_id, row.provider_txn_id, is_transfer=False)
    )


def _recurring(
    builder: _Builder,
    bill: _Recurring,
    months: Sequence[tuple[int, int]],
    amounts: Mapping[tuple[int, int], Decimal],
) -> None:
    for month in months:
        charge = _Charge(
            bill.account, _clamp_day(*month, bill.day), amounts[month], bill.merchant, bill.raw
        )
        builder.add_charge(bill.name, charge, month)


def _task_60_scenarios(builder: _Builder, months: Sequence[tuple[int, int]]) -> None:
    builder.add_charge(
        COSTCO_PURCHASE.name, COSTCO_PURCHASE.charge, _month(COSTCO_PURCHASE.charge.date)
    )
    for refund in REFUNDS:
        _refund(builder, refund)
    for sub in SUBSCRIPTIONS:
        amounts = {
            m: sub.new_amount
            if sub.first_price_month is not None and m >= sub.first_price_month
            else sub.amount
            for m in months
        }
        _recurring(builder, sub, months, amounts)
    insurance_months = [m for m in months if m[1] in CAR_INSURANCE_MONTHS]
    _recurring(
        builder,
        CAR_INSURANCE,
        insurance_months,
        {m: CAR_INSURANCE_PREMIUMS[m[0]] for m in insurance_months},
    )
    for purchase in LARGE_PURCHASES:
        builder.add_charge(purchase.name, purchase.charge, _month(purchase.charge.date))


def _decoy(builder: _Builder) -> None:
    merchant = _merchant(DECOY_MERCHANT)
    year, month = DECOY_PURCHASE_DATE.year, DECOY_PURCHASE_DATE.month
    purchase = SeedTransaction(
        txn_id(TRANSFER_DECOY, year, month, "out"),
        DECOY_PURCHASE_ACCOUNT,
        DECOY_PURCHASE_DATE,
        -DECOY_AMOUNT,
        DECOY_RAW,
        merchant.normalized_name,
        merchant.category,
    )
    deposit = SeedTransaction(
        txn_id(TRANSFER_DECOY, year, month, "in"),
        DECOY_DEPOSIT_ACCOUNT,
        DECOY_PURCHASE_DATE + dt.timedelta(days=1),
        DECOY_AMOUNT,
        DECOY_DEPOSIT_RAW,
        None,
        None,
    )
    builder.add_pair(TRANSFER_DECOY, purchase, deposit, is_transfer=False)


def build_scenarios(
    everyday: Sequence[SeedTransaction], months: Sequence[tuple[int, int]]
) -> tuple[tuple[SeedTransaction, ...], Mapping[str, SeedScenario]]:
    """Scenario transactions (sorted by date, then id) and the manifest, by scenario name."""
    builder = _Builder()
    for flow in MONTHLY_TRANSFERS:
        for month in months:
            builder.add_flow(flow, month, flow.amount)
    builder.add_flow(SAVINGS_WITHDRAWAL, SAVINGS_WITHDRAWAL_MONTH, SAVINGS_WITHDRAWAL.amount)
    _decoy(builder)
    _task_60_scenarios(builder, months)
    # Card payments last: they pay for every other card row, scenario rows included.
    non_payment_rows = [*everyday, *builder.rows]
    for flow in CARD_PAYMENTS:
        _card_payments(builder, flow, months, non_payment_rows)

    descriptions = {
        **{f.name: f.description for f in (*CARD_PAYMENTS, *MONTHLY_TRANSFERS)},
        SAVINGS_WITHDRAWAL.name: SAVINGS_WITHDRAWAL.description,
        TRANSFER_DECOY: DECOY_DESCRIPTION,
        **{s.name: s.description for s in (COSTCO_PURCHASE, *REFUNDS, *SUBSCRIPTIONS)},
        CAR_INSURANCE.name: CAR_INSURANCE.description,
        **{p.name: p.description for p in LARGE_PURCHASES},
    }
    order = (
        CARD_PAYMENT_ALEX,
        CARD_PAYMENT_SAM,
        TRANSFER_JOINT_TO_SAVINGS,
        TRANSFER_SAM_TO_JOINT,
        TRANSFER_SAVINGS_WITHDRAWAL,
        TRANSFER_DECOY,
        COSTCO_SPLIT_PURCHASE,
        REFUND_SAME_MONTH,
        REFUND_CROSS_MONTH,
        SUBSCRIPTION_PRICE_INCREASE,
        SUBSCRIPTION_STEADY,
        BILL_CAR_INSURANCE,
        LARGE_PURCHASE_LAPTOP,
        LARGE_PURCHASE_FURNITURE,
        LARGE_PURCHASE_HOME_REPAIR,
    )
    manifest = {
        name: SeedScenario(
            name=name,
            description=descriptions[name],
            transaction_ids=tuple(builder.ids[name]),
            pairs=tuple(builder.pairs.get(name, ())),
            refunds=tuple(builder.refunds.get(name, ())),
            suggested_split=COSTCO_SPLIT if name == COSTCO_SPLIT_PURCHASE else (),
        )
        for name in order
    }
    rows = tuple(sorted(builder.rows, key=lambda t: (t.date, t.provider_txn_id)))
    return rows, MappingProxyType(manifest)
