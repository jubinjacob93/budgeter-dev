# Seed scenarios

The seed household (`make seed`, tasks 6 and 7) has everyday transactions, such as purchases, paychecks and interest, plus **named scenarios**: known situations a feature must handle, with a known answer. Tests reference a scenario by its name and never hard-code its transaction ids.

Scenarios are defined in `scripts/seed_scenarios.py`. The generator returns them in `generate_seed_data().scenarios`, the manifest. The manifest is test-only: the seed writer stores scenario transactions like any others and never writes the manifest to the database.

## Scenarios

All accounts belong to the seed household: Joint Checking and Joint Savings (joint, under Alex's connection), Alex's Credit Card, Sam's Checking and Sam's Credit Card. Amounts are signed as in plan § 6: the outgoing leg is negative, the incoming leg positive.

| Scenario | What it is | Accounts (out → in) | Dates and amounts | Expected outcome | Used by |
|---|---|---|---|---|---|
| `card_payment_alex` | Alex's credit card is paid in full every month | Joint Checking → Alex's Credit Card | The 15th of every month, 2023-01 to 2026-10. Each payment is minus the card's net total for the previous month: every card transaction dated in that month except card-payment legs. The 2023-01 payment pays the opening balance. A month with a zero or positive net total is followed by no payment. As a result, the card's final balance is its October 2026 net total. In 2023-09 the card leg posts 2 days after the checking leg | Transfer (every pair) | Task 14 |
| `card_payment_sam` | Sam's credit card is paid in full every month | Sam's Checking → Sam's Credit Card | As `card_payment_alex`. In 2026-02 the card leg posts 1 day later | Transfer (every pair) | Task 14 |
| `transfer_joint_to_savings` | Surplus cash moves from checking to savings | Joint Checking → Joint Savings | $7,800.00 on the 20th of every month, 2023-01 to 2026-10. In 2024-06 the outgoing leg is on 2024-06-30 and the incoming leg on 2024-07-01, which crosses a month boundary | Transfer (every pair) | Task 14 |
| `transfer_sam_to_joint` | Sam sends money to the joint account; the pair crosses the two users' connections | Sam's Checking → Joint Checking | $3,500.00 on the 16th of every month, 2023-01 to 2026-10. In 2025-03 the incoming leg posts 3 days later (2025-03-19) | Transfer (every pair) | Task 14 |
| `transfer_savings_withdrawal` | One withdrawal from savings | Joint Savings → Joint Checking | $3,000.00 on 2025-08-04, once | Transfer | Task 14 |
| `transfer_decoy` | Looks like a transfer but is not: a purchase, then a deposit of the same amount one day later on another account | Sam's Checking (purchase at REI, `REI #11 SEATTLE WA`, Shopping) → Joint Checking (`MOBILE DEPOSIT REF 0042`, uncategorized) | −$186.40 on 2025-05-09, +$186.40 on 2025-05-10 | **Not** a transfer | Task 14 |

Transfer and card-payment legs are uncategorized (`category_id` and `merchant_id` `NULL`) and have `is_transfer` `false`. Detecting them and setting `is_transfer` is task 14. Their descriptions are bank-style, for example `ONLINE TRANSFER TO SAV ...4821`, `PAYMENT - THANK YOU` or `AUTOPAY PAYMENT`. The account-number fragments are invented.

Balances: every seed account's `balance` is its opening balance on 2022-12-31 (in `scripts/seed_catalog.py`) plus every seed transaction on it. The transfer amounts and opening balances are chosen so that checking and savings never end a month below $0, checking never ends one above $25,000, and the cards never end one above $0.

## Looking up a scenario from a test

```python
from seed_generator import generate_seed_data

data = generate_seed_data()
scenario = data.scenarios["card_payment_alex"]
scenario.name  # "card_payment_alex"
scenario.description  # one line
scenario.transaction_ids  # provider_txn_id of every transaction in the scenario
for pair in scenario.pairs:
    pair.outgoing  # provider_txn_id of the negative leg
    pair.incoming  # provider_txn_id of the positive leg
    pair.is_transfer  # the expected answer (False only for transfer_decoy)
```

Unit tests use the generator's output directly. Integration tests load the seed through the writer inside the rolled-back `db_session` (plan § 9), then look up stored rows by `provider = 'seed'` and the ids from the manifest.

## Id format

Every scenario transaction's `provider_txn_id` is `seed-scn-<scenario>-<YYYY-MM>-<leg>`:

- `<scenario>` is the scenario name with `_` replaced by `-`
- `<YYYY-MM>` is the scenario's month, that is, the month of the outgoing leg (an incoming leg that posts in the next month keeps it)
- `<leg>` is `out` (negative) or `in` (positive)

For example: `seed-scn-card-payment-alex-2024-03-out`. Ids are the same on every run. Everyday transactions use `seed-YYYY-MM-NNNN` and never start with `seed-scn-`.

## Still to come

Task 60 adds the remaining scenarios: same-month and cross-month refunds, a Costco-style purchase for splitting, subscriptions with a price increase, a semi-annual bill and large one-off purchases. Those scenarios are for tasks 15, 49, 50 and 51.
