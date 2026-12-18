# 60. Generate seed data: refunds, subscriptions and purchases

Depends on: 7

## Goal

The seed household contains the cases that later features must handle, each with a known answer: a Costco purchase to split (task 49), a same-month and a cross-month refund (task 15), a subscription with a price increase and a steady one, plus a semi-annual insurance bill (task 50), and large one-off purchases (task 51). Each case is a named scenario in task 7's manifest and in `_docs/seed-scenarios.md`, so tests look it up by name and never hard-code ids. Everyday transactions stay exactly as they are. Card payments and balances change because the new charges are added, and the task 7 balance rules still hold.

## Acceptance criteria

### Rules kept from task 7

- [ ] Every task 7 rule under "Scenario rows and ids" still holds for the new rows. Scenarios stay in `scripts/seed_scenarios.py`. `generate_seed_data` stays pure and deterministic. The everyday-row hash test (`EVERYDAY_SHA256`, 2,417 rows) passes unchanged. Scenario rows use fixed values and no randomness. Their ids are `seed-scn-<scenario>-<YYYY-MM>-<leg>`, unique and the same on every run. Scenario rows follow plan § 6: provider `seed`, `notes` `NULL`, two-decimal amounts from integer cents, no zero amounts, dates from 2023-01-01 to 2026-10-31, and `is_transfer` `false` on every row
- [ ] Id legs for the new scenarios: a charge is `out` and a refund is `in`. A refund's id uses the original purchase's month, the same way task 7's delayed incoming legs keep the outgoing leg's month. Example: `seed-scn-refund-cross-month-2025-09-in` for a refund that posts in 2025-10
- [ ] Every new scenario row is categorized. `category_id` and `merchant_id` are both set, and the category is the merchant's category
- [ ] **New merchants are kept out of the everyday draw.** The everyday generator picks merchants from `catalog.MERCHANTS` through `by_category` and the `spending` list, so adding a merchant there would change the random stream and every everyday row. The new merchants go in a separate catalog tuple, and `SeedData.merchants` includes both tuples. New categories go in `catalog.CATEGORIES`, which the everyday generator does not iterate. The hash test is the check
- [ ] The new scenarios are built before the card payments in `build_scenarios`, so each card payment pays for the new charges and refunds on that card, as task 7's "Card payment amounts" rule already requires

### New categories and merchants

- [ ] Two new categories: `Subscriptions` and `Insurance`, both in group `Bills & Utilities`
- [ ] New merchants, each with one category, a signed amount range that does not include zero and covers its scenario amounts, and at least two catalog raw variants that contain its name. This keeps task 6's catalog-level merchant tests passing:
  - `Costco`: Groceries
  - `Netflix`: Subscriptions
  - `Spotify`: Subscriptions
  - a made-up car insurer (for example `Cascade Mutual Insurance`): Insurance
  - `Best Buy`: Shopping
  - `IKEA`: Home Improvement
  - a made-up local contractor (for example `Northgate Home Repair`): Home Improvement
- [ ] No new category or merchant name starts with `Test`

### Scenarios

Each item is one named entry in the manifest. Dates and amounts are fixed constants that the engineer picks inside the given limits and documents in `_docs/seed-scenarios.md`.

- [ ] **`costco_split_purchase`:** one Costco purchase on Joint Checking, between −$400.00 and −$500.00, categorized as Groceries, with a Costco catalog raw variant. The manifest stores a suggested three-way split (see Manifest). No `transaction_splits` rows are written
- [ ] **`refund_same_month`:** an Amazon purchase on Alex's Credit Card and a full refund of it later in the same calendar month, on the same account. The refund is positive and equals minus the purchase. The purchase amount is inside Amazon's catalog range
- [ ] **`refund_cross_month`:** a Target purchase on Sam's Credit Card and a partial refund of it on the same account in the following calendar month. The refund is positive and smaller than the purchase's absolute amount. The purchase amount is inside Target's catalog range
- [ ] Both refunds have the original's merchant, account and category, and use one of the merchant's catalog raw variants, so task 12 normalizes them without a special case
- [ ] **`subscription_price_increase`:** a Netflix charge on Alex's Credit Card on the same day of every month from 2023-01 to 2026-10. It is −$15.49 every month through 2025-03 and −$17.99 every month from 2025-04 on. Every charge uses the same raw description
- [ ] **`subscription_steady`:** a Spotify charge of −$11.99 on Alex's Credit Card on the same day of every month from 2023-01 to 2026-10. Every charge uses the same raw description. The day is not Netflix's day
- [ ] **`bill_car_insurance`:** a charge from the car insurer on Joint Checking on the same day of every January and July from 2023-01 to 2026-07 (8 charges). The charge is about −$640, the same in both months of a year, and its absolute amount rises a little each January (for example −$612.40, −$628.80, −$641.30, −$659.10)
- [ ] **`large_purchase_laptop`:** one Best Buy charge of about −$1,900 on Alex's Credit Card
- [ ] **`large_purchase_furniture`:** one IKEA charge of about −$2,400 on Alex's Credit Card, in a different month from the laptop
- [ ] **`large_purchase_home_repair`:** one charge from the contractor of about −$3,100 on Joint Checking
- [ ] Each large purchase's absolute amount is at least twice the largest absolute amount of any negative everyday transaction. The test computes that maximum from the generated everyday rows and does not use a constant
- [ ] No two of the new scenarios share a transaction, and none of the new scenarios has `pairs`

### Manifest

- [ ] `SeedScenario` gets two new fields, both empty tuples by default, so task 7's scenarios do not change:
  - `refunds`: a tuple of frozen `RefundLink(original, refund, is_transfer)` objects, where `original` is the purchase's `provider_txn_id` and `refund` is the refund's. **The "not a transfer" flag is stored in `RefundLink.is_transfer`, which is `False` for both refund scenarios.** Refunds are not `ScenarioPair`s, because task 7's pair rule requires legs of equal and opposite amounts on different accounts. That rule and its test stay as they are, for `pairs` only
  - `suggested_split`: a tuple of frozen `SplitPart(category, amount)` objects. Only `costco_split_purchase` has parts: three parts with three different existing categories (for example Groceries, Shopping and Pharmacy). Every part is negative, and the parts sum exactly to the Costco amount
- [ ] `refund_same_month` and `refund_cross_month` each have exactly one `RefundLink`. The other new scenarios list their rows in `transaction_ids` only
- [ ] Unit tests check, without a database:
  - every id in `refunds` exists and is in that scenario's `transaction_ids`
  - every `seed-scn-` transaction still belongs to exactly one scenario
  - every scenario's ids contain its name and the right month (a refund uses its original's month), not only the ids of pairs as task 7's test checks today
  - the manifest is equal on two calls

### Task 6 criteria narrowed to everyday rows

These two task 6 criteria are **intentionally changed** by this task, and their tests are changed to match. This is not a regression:

- [ ] Task 6 said: *"each merchant's amounts stay inside its catalog range"* (Transactions, the sign and amount criterion). From now on this applies to **everyday rows only**. A refund is positive while its merchant's range is negative. Scenario amounts are checked by the scenario criteria above
- [ ] Task 6 said: *"Each merchant appears with at least two distinct `merchant_raw` values in the generated data."* From now on this applies to **everyday rows and the merchants in `catalog.MERCHANTS` only**. The new merchants appear only in scenario rows, and some of them appear once or always with the same description. The catalog-level rule that every merchant has at least two raw *variants* in the catalog still holds for every merchant
- [ ] Task 7's narrowing (`merchant_raw` from the catalog and the 3–8% uncategorized share, both on everyday rows) still holds. Every other task 6 criterion still applies to the whole data set, including "Between 2,000 and 6,000 transactions in total"

### Balances and transfer retune

The new charges take roughly $12,000 out of Joint Checking over the 46 months, directly or through Alex's card payments. Task 7's lowest Joint Checking month-end was $7,904, so the transfer amounts must be retuned.

- [ ] As in task 7, only the amounts of `transfer_joint_to_savings` and `transfer_sam_to_joint` and the opening balances in `scripts/seed_catalog.py` may change to meet the rules below. Each monthly transfer is still the same amount every month. Scenario amounts and dates are chosen first and are not tuned to fix balances
- [ ] Every account's `balance` still equals its opening balance plus all of its seed transactions
- [ ] Re-checked after the retune, at every month-end from 2023-01-31 to 2026-10-31:
  - Joint Checking, Joint Savings and Sam's Checking are ≥ $0
  - both credit cards are ≤ $0
  - **both checking accounts are ≤ $25,000**
- [ ] **Savings covers the withdrawal:** Joint Savings' running balance at the end of the day of `transfer_savings_withdrawal` (2025-08-04), after the −$3,000.00 leg, is ≥ $0. A unit test checks this on that day, not only at month-end
- [ ] Task 7's existing balance, transfer and card-payment tests pass. A test that pins the old transfer amount ($7,800.00 or $3,500.00) is changed to read the amount from `seed_scenarios`. `_docs/seed-scenarios.md` shows the new amounts

### Documentation

- [ ] `_docs/seed-scenarios.md` has one row per new scenario: name, what it is, account, dates and amounts, the expected outcome and the task that uses it:
  - `costco_split_purchase`: 49
  - both refunds: 15, and "not a transfer" for 14
  - both subscriptions: 50 and 51 (the price increase)
  - `bill_car_insurance`: 50 (a semi-annual interval) and 19 (a non-monthly budget)
  - large purchases: 51
- [ ] The doc also explains the `refunds` and `suggested_split` manifest fields (in the lookup example) and the `out`/`in` legs of charges and refunds. The "Still to come" section is removed. The introduction says the scenarios come from tasks 7 and 60
- [ ] The test that compares the scenario names in the doc with the manifest (both ways) still passes with all 15 scenarios
- [ ] `_docs/tasks.md`: in tasks 15, 49, 50 and 51, the words naming the seed refund scenarios, the Costco-style purchase, the seed subscriptions and the large transactions link to `_docs/seed-scenarios.md`

### Existing development database and tests

- [ ] On a database seeded by task 7, `make seed` inserts the new categories, merchants and transactions, leaves existing rows unchanged, prints task 7's balance warning naming the accounts whose stored balance differs, and exits 0
- [ ] The writer-twice integration test still passes: the second run creates nothing, and the stored rows (including the new categories, merchants, scenario transactions and computed balances) equal the generator's output
- [ ] **The whole test suite passes** on a freshly migrated empty database, and on a database where `make migrate` then `make seed` twice were run with this task's code, in a Compose project other than the developer's (QA uses `budgeterqa`). A database seeded by task 6 or 7 is stale and must be reset first
- [ ] `make lint` passes, and CI is green on the pushed commit with the new tests passing, not skipped

## Out of scope

- Writing `transaction_splits` rows and validating that splits sum to the parent. Task 49
- Detecting refunds and netting them against their category. Task 15
- Detecting recurring bills, predicting the next charge and flagging price increases. Task 50
- Large-transaction and price-increase alerts and their thresholds. Task 51
- Non-monthly budgets for the insurance bill. Task 19 (the scenario doc only lists it under "Used by")
- Detecting transfers, and making sure refunds are not detected as transfers. Task 14
- The real category list. Task 13 replaces the temporary categories, including Subscriptions and Insurance
- Shifting seed and manifest dates (including the 2025-04 price increase) for demo mode. Task 53
- Resetting the developer's database. The human does it once, after this task merges

## Constraints

- Stay inside `scripts/`, `tests/`, `_docs/seed-scenarios.md` and the task 15, 49, 50 and 51 entries in `_docs/tasks.md`. No change to `src/budgeter/`, no migration, and no change to the `Makefile`, `Dockerfile` or `_docs/plan.md`
- No new dependencies. Use the standard library and SQLAlchemy 2.0
- Task 6's and task 7's determinism rules: no module-level `random`, `uuid`, `date.today()`, `datetime.now()`, environment input or iteration over sets. `seed_scenarios.py` still uses no randomness, and its AST test must still pass
- Do not touch `_everyday_transactions`, `_month_transactions` or anything they read (`catalog.MERCHANTS`, `MONTHLY_PURCHASES`, `MONTHLY_UNCATEGORIZED`, `UNKNOWN_MERCHANTS`, `PAYCHECKS`, `INTEREST`, `PURCHASE_ACCOUNTS`, `RANDOM_SEED`)
- The writer stays insert-only and never writes the manifest to the database
- All data is made up. Brand names (Costco, Netflix, Spotify, Amazon, Target, Best Buy, IKEA) are used only as merchant names. The insurer and the contractor are invented
- **Development database:** the engineer and QA never seed or reset the developer's database or volume. Check seeding end to end in a separate Compose project (QA uses `budgeterqa`) and tear it down afterwards, following `_docs/team/qa-engineer.md`
- Plan § 3 (F3 refunds and splits, F4 non-monthly budgets, F7 recurring bills and a seeded price increase, F8 large-transaction alerts), § 6 (sign convention; `transaction_splits` have the same sign as the parent and sum to it), § 7 (deduplicate on the provider's transaction ID) and § 9 (tests load seed data through the writer in a rolled-back session; seed scenarios are looked up by name)

## Implementation notes

- **Catalog** (`scripts/seed_catalog.py`): `Subscriptions` and `Insurance` (group `Bills & Utilities`) added to `CATEGORIES`. The seven new merchants are in a separate `SCENARIO_MERCHANTS` tuple, never in `MERCHANTS`; `SeedData.merchants` is `MERCHANTS + SCENARIO_MERCHANTS`. The invented insurer is `Cascade Mutual Insurance` and the contractor `Northgate Home Repair`. The everyday hash test passes unchanged (2,417 rows).
- **Scenarios** (`scripts/seed_scenarios.py`): `RefundLink` and `SplitPart` are frozen dataclasses. `SeedScenario.refunds` and `.suggested_split` default to `()`. The nine scenarios are built by `_task_60_scenarios`, after the decoy and before the card payments. Every date and amount is a constant in that module and is listed in `_docs/seed-scenarios.md`. A refund's id is its purchase's id with `-out` replaced by `-in`.
- **Retune**: only `transfer_joint_to_savings` changed, from $7,800.00 to $7,500.00. Sam's transfer and every opening balance are unchanged. Month-end ranges after the retune: Joint Checking $5,821.98 to $12,153.00 (it was down to −$3,478.02 before the retune), Sam's Checking $1,032.00 to $4,912.28, Joint Savings from $32,390.58 up, Alex's card −$3,873.02 to −$436.93 and Sam's card −$1,623.66 to −$182.91. Joint Savings is $255,198.24 at the end of 2025-08-04. The largest everyday purchase is −$318.07, so the smallest large purchase ($1,899.99) is well over twice it.
- **Tests**: `test_seed_generator.py` narrows the two task 6 criteria to everyday rows (and `catalog.MERCHANTS` for the raw-values rule). It adds checks that scenario merchants stay out of everyday rows and that the new categories and merchants exist. `test_seed_scenarios.py` now checks the exact id of every scenario row, not only pair legs (name, month, `out`/`in`, a refund using its original's month). It also checks the refund links and the split, each new scenario, the withdrawal-day savings balance, and that the doc shows the transfer amounts from `seed_scenarios` (no test pinned $7,800 before). A new integration test simulates a task 7 database (no task 60 rows, the $7,800 transfer rows, stale balances) and checks that a re-run inserts only the new rows, changes no existing row and reports the stale balances.
- **Checked end to end** in a throwaway Compose project `budgetereng` (ports 55432/58000). The developer's `budgeter-dev` stack and volume were not touched.
  - Full suite on a freshly migrated empty database: 245 passed, none skipped.
  - Seeded with `main`'s task 7 code from a git worktree, then with this branch: exit 0. It created 2 categories, 7 merchants and 108 transactions, and 2,789 transactions already existed. The warning named Joint Checking, Joint Savings, Alex's Credit Card and Sam's Checking.
  - Fresh volume, migrate, seed twice: the second run created nothing (13 categories, 29 merchants, 2,897 transactions). Full suite on it: 245 passed.
  - Torn down with `docker compose -p budgetereng down -v --rmi local`, and the `budgetereng-api` image was removed by name. The worktree was removed.
- `make test` was not run against the developer's `DATABASE_URL`. The suite was run with `DATABASE_URL` pointed at the throwaway database instead. `make lint` passes. CI has not run yet, because the branch is not pushed.

## QA verdict

(QA adds its PASS or FAIL verdict here.)
