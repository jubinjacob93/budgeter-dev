# Seed scenarios

The seed household (`make seed`, task 6) has everyday transactions, such as purchases, paychecks and interest, plus **named scenarios** from tasks 7 and 60: known situations a feature must handle, with a known answer. Tests reference a scenario by its name and never hard-code its transaction ids.

Scenarios are defined in `scripts/seed_scenarios.py`. The generator returns them in `generate_seed_data().scenarios`, the manifest. The manifest is test-only: the seed writer stores scenario transactions like any others and never writes the manifest to the database.

## Scenarios

All accounts belong to the seed household: Joint Checking and Joint Savings (joint, under Alex's connection), Alex's Credit Card, Sam's Checking and Sam's Credit Card. Amounts are signed as in plan § 6: the outgoing leg and every charge are negative, the incoming leg and every refund positive.

| Scenario | What it is | Accounts (out → in) | Dates and amounts | Expected outcome | Used by |
|---|---|---|---|---|---|
| `card_payment_alex` | Alex's credit card is paid in full every month | Joint Checking → Alex's Credit Card | The 15th of every month, 2023-01 to 2026-10. Each payment is minus the card's net total for the previous month: every card transaction dated in that month except card-payment legs. The 2023-01 payment pays the opening balance. A month with a zero or positive net total is followed by no payment. As a result, the card's final balance is its October 2026 net total. In 2023-09 the card leg posts 2 days after the checking leg | Transfer (every pair) | Task 14 |
| `card_payment_sam` | Sam's credit card is paid in full every month | Sam's Checking → Sam's Credit Card | As `card_payment_alex`. In 2026-02 the card leg posts 1 day later | Transfer (every pair) | Task 14 |
| `transfer_joint_to_savings` | Surplus cash moves from checking to savings | Joint Checking → Joint Savings | $7,500.00 (task 7: $7,800.00; lowered in task 60 for the new charges) on the 20th of every month, 2023-01 to 2026-10. In 2024-06 the outgoing leg is on 2024-06-30 and the incoming leg on 2024-07-01, which crosses a month boundary | Transfer (every pair) | Task 14 |
| `transfer_sam_to_joint` | Sam sends money to the joint account; the pair crosses the two users' connections | Sam's Checking → Joint Checking | $3,500.00 on the 16th of every month, 2023-01 to 2026-10. In 2025-03 the incoming leg posts 3 days later (2025-03-19) | Transfer (every pair) | Task 14 |
| `transfer_savings_withdrawal` | One withdrawal from savings | Joint Savings → Joint Checking | $3,000.00 on 2025-08-04, once | Transfer | Task 14 |
| `transfer_decoy` | Looks like a transfer but is not: a purchase, then a deposit of the same amount one day later on another account | Sam's Checking (purchase at REI, `REI #11 SEATTLE WA`, Shopping) → Joint Checking (`MOBILE DEPOSIT REF 0042`, uncategorized) | −$186.40 on 2025-05-09, +$186.40 on 2025-05-10 | **Not** a transfer | Task 14 |
| `costco_split_purchase` | One large Costco run, to be split across categories | Joint Checking (`COSTCO WHSE #0110 SEATTLE WA`, Groceries) | −$462.37 on 2024-11-23, once. Suggested split: Groceries −$301.55, Shopping −$112.40, Pharmacy −$48.42 | Split into the three suggested parts, which sum to the purchase. The seed writes no `transaction_splits` rows | Task 49 |
| `refund_same_month` | An Amazon purchase refunded in full in the same month | Alex's Credit Card (Amazon, Shopping) | −$149.99 on 2024-03-05 (`AMAZON.COM*2K4L19 AMZN.COM/BILL WA`), +$149.99 refund on 2024-03-19 (`Amazon.com`) | Refund linked to its purchase; the pair nets to $0 in Shopping. **Not** a transfer | Task 15; task 14 (not a transfer) |
| `refund_cross_month` | A Target purchase partly refunded the following month | Sam's Credit Card (Target, Shopping) | −$164.80 on 2025-09-27 (`TARGET #1234 SEATTLE WA`), +$42.50 refund on 2025-10-06 (`TARGET 00012345`) | Refund linked to its purchase across the month boundary. **Not** a transfer | Task 15; task 14 (not a transfer) |
| `subscription_price_increase` | A Netflix subscription whose price goes up | Alex's Credit Card (`NETFLIX.COM`, Netflix, Subscriptions) | The 7th of every month, 2023-01 to 2026-10: −$15.49 through 2025-03, −$17.99 from 2025-04 | Recurring monthly bill. Price increase from $15.49 to $17.99 in 2025-04 | Tasks 50, 51 (the price increase) |
| `subscription_steady` | A Spotify subscription at one price | Alex's Credit Card (`SPOTIFY USA`, Spotify, Subscriptions) | −$11.99 on the 22nd of every month, 2023-01 to 2026-10 | Recurring monthly bill, no price change | Tasks 50, 51 |
| `bill_car_insurance` | A semi-annual car-insurance premium | Joint Checking (`CASCADE MUTUAL INS PREM 88213`, Cascade Mutual Insurance, Insurance) | The 12th of every January and July, 2023-01 to 2026-07 (8 charges). Same amount in both months of a year: −$612.40 (2023), −$628.80 (2024), −$641.30 (2025), −$659.10 (2026) | Recurring bill every 6 months; a budget that is not monthly | Task 50 (semi-annual interval), task 19 (non-monthly budget) |
| `large_purchase_laptop` | A one-off laptop | Alex's Credit Card (`BEST BUY #00412 SEATTLE WA`, Best Buy, Shopping) | −$1,899.99 on 2024-08-24, once | Large-transaction alert | Task 51 |
| `large_purchase_furniture` | One-off furniture | Alex's Credit Card (`IKEA #0410 RENTON WA`, IKEA, Home Improvement) | −$2,389.45 on 2025-02-15, once | Large-transaction alert | Task 51 |
| `large_purchase_home_repair` | A one-off repair by a local contractor | Joint Checking (`NORTHGATE HOME REPAIR LLC`, Northgate Home Repair, Home Improvement) | −$3,125.00 on 2025-06-10, once | Large-transaction alert | Task 51 |

Each large purchase is at least twice the largest everyday purchase (a unit test computes that maximum from the generated rows). The Costco, Netflix, Spotify, insurer, Best Buy, IKEA and contractor merchants appear only in these scenario rows, never in everyday ones; the insurer and the contractor are invented. Every task 60 row is categorized as its merchant, and every refund has its purchase's merchant, account and category, with one of the merchant's catalog raw descriptions. The task 60 card charges are paid by `card_payment_alex` and `card_payment_sam` like any other card row.

Transfer and card-payment legs are uncategorized (`category_id` and `merchant_id` `NULL`) and have `is_transfer` `false`. Detecting them and setting `is_transfer` is task 14. Their descriptions are bank-style, for example `ONLINE TRANSFER TO SAV ...4821`, `PAYMENT - THANK YOU` or `AUTOPAY PAYMENT`. The account-number fragments are invented.

Balances: every seed account's `balance` is its opening balance on 2022-12-31 (in `scripts/seed_catalog.py`) plus every seed transaction on it. The transfer amounts and opening balances are chosen so that checking and savings never end a month below $0, checking never ends one above $25,000, and the cards never end one above $0. Joint Savings also stays at or above $0 at the end of 2025-08-04, the day of `transfer_savings_withdrawal`.

## Looking up a scenario from a test

```python
from seed_generator import generate_seed_data

data = generate_seed_data()
scenario = data.scenarios["card_payment_alex"]
scenario.name  # "card_payment_alex"
scenario.description  # one line
scenario.transaction_ids  # provider_txn_id of every transaction in the scenario
for pair in scenario.pairs:  # task 7 scenarios only; empty for the others
    pair.outgoing  # provider_txn_id of the negative leg
    pair.incoming  # provider_txn_id of the positive leg
    pair.is_transfer  # the expected answer (False only for transfer_decoy)

refund = data.scenarios["refund_cross_month"]
for link in refund.refunds:  # one RefundLink in each refund scenario; empty elsewhere
    link.original  # provider_txn_id of the purchase
    link.refund  # provider_txn_id of the refund
    link.is_transfer  # False: a refund is not a transfer (task 14)

costco = data.scenarios["costco_split_purchase"]
for part in costco.suggested_split:  # three SplitParts here; empty elsewhere
    part.category  # an existing category name
    part.amount  # negative; the parts sum exactly to the Costco amount
```

A refund is not a `ScenarioPair`: a partial refund is smaller than its purchase, and both rows are on the same account. The single-charge, subscription and insurance scenarios list their rows in `transaction_ids` only.

Unit tests use the generator's output directly. Integration tests load the seed through the writer inside the rolled-back `db_session` (plan § 9), then look up stored rows by `provider = 'seed'` and the ids from the manifest.

## Id format

Every scenario transaction's `provider_txn_id` is `seed-scn-<scenario>-<YYYY-MM>-<leg>`:

- `<scenario>` is the scenario name with `_` replaced by `-`
- `<YYYY-MM>` is the scenario's month, that is, the month of the outgoing leg (an incoming leg that posts in the next month keeps it). For a charge it is the charge's month; a refund keeps its original purchase's month
- `<leg>` is `out` (negative) or `in` (positive). A charge is `out`, a refund is `in`

For example: `seed-scn-card-payment-alex-2024-03-out`, or `seed-scn-refund-cross-month-2025-09-in` for the refund that posts on 2025-10-06. Ids are the same on every run. Everyday transactions use `seed-YYYY-MM-NNNN` and never start with `seed-scn-`.
