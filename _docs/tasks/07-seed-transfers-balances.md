# 7. Generate seed data: transfers, card payments and balances

Depends on: 6

## Goal

The seed household moves money between its own accounts the way a real one does. Credit cards are paid in full every month, checking feeds savings, and the second user sends money to Joint Checking. Every account balance follows from an opening balance plus its transactions. Each of these flows is a named scenario in a manifest that the generator returns and `_docs/seed-scenarios.md` documents, so later tasks (14 first) can test against a known answer without hard-coding ids. Everyday transactions from task 6 stay exactly as they are. Scenario rows are added beside them with their own `seed-scn-` ids.

## Acceptance criteria

### Scenario rows and ids

- [ ] Scenario definitions live in a new `scripts/seed_scenarios.py`, separate from the everyday catalog in `scripts/seed_catalog.py`. The generator (`generate_seed_data`) stays a pure function and still returns everything in one `SeedData`
- [ ] **Every everyday transaction is unchanged.** A unit test computes a SHA-256 over the everyday transactions (every field of each `SeedTransaction`, in output order) and compares it with a constant recorded from the task 6 generator at commit `3a08f43`, before any change. Scenario rows never draw from the everyday `random.Random` stream. They use fixed values, values computed from the everyday rows (card payments), or a separate `random.Random` with its own fixed seed
- [ ] Every scenario transaction's `provider_txn_id` starts with `seed-scn-`, contains the scenario name and the month (for example `seed-scn-card-payment-alex-2024-03-out`), is unique across all seed transactions, and is the same on every run. No everyday id starts with `seed-scn-`
- [ ] Scenario transactions follow plan § 6 and task 6: `provider` `seed`, `notes` `NULL`, two-decimal `Decimal` amounts from integer cents, no zero amounts, money out negative and money in positive, dates within 2023-01-01 to 2026-10-31
- [ ] Transfer and card-payment legs have `category_id` and `merchant_id` both `NULL` and `is_transfer` `false`. Detecting them and setting `is_transfer` is task 14. Their `merchant_raw` values are realistic bank descriptions, such as `ONLINE TRANSFER TO SAV ...4821`, `ONLINE TRANSFER FROM CHK ...1180`, `PAYMENT - THANK YOU` and `AUTOPAY PAYMENT`

### Scenarios

Each item below is one named entry in the manifest (see Manifest and documentation).

- [ ] **`card_payment_alex`:** on the 15th of every month from 2023-01 to 2026-10, Joint Checking pays the first user's credit card. Each payment has two legs: a negative one on Joint Checking and a positive one on the card, with equal absolute amounts
- [ ] **`card_payment_sam`:** the same for the second user's credit card, paid from the second user's checking
- [ ] **Card payment amounts:** the payment in month M equals minus the card's net total for month M−1. That total covers every card transaction dated in M−1 except card-payment legs (charges, plus any refunds once task 60 adds them). The 2023-01 payment pays the card's opening balance. If a month's net total is zero or positive, no payment is made the next month. As a result, each card's balance on 2026-10-31 equals the net total of its October 2026 transactions
- [ ] **`transfer_joint_to_savings`:** a fixed amount every month from Joint Checking to Joint Savings (two legs, equal and opposite)
- [ ] **`transfer_sam_to_joint`:** a fixed amount every month from the second user's checking to Joint Checking. This pair crosses the two users' connections
- [ ] **`transfer_savings_withdrawal`:** one transfer from Joint Savings to Joint Checking, in a fixed month, for a round amount such as $3,000
- [ ] **Leg timing:** most pairs post both legs on the same day. Across the transfer and card-payment scenarios, at least three pairs post the incoming leg 1–3 days after the outgoing leg, and at least one of those pairs crosses a month boundary (outgoing leg on the last day of a month, incoming leg in the next month). The incoming leg is never dated before the outgoing leg
- [ ] **`transfer_decoy`:** one pair that is *not* a transfer but looks like one. It is an ordinary purchase at a catalog merchant (with that merchant's category, merchant and a catalog raw variant, amount inside the merchant's range) on one account, plus a deposit of the same absolute amount on a different household account one day later. The deposit uses an uncategorized description such as `MOBILE DEPOSIT REF 0042` (`category_id` and `merchant_id` `NULL`). The manifest marks the pair as not a transfer

### Balances

- [ ] `scripts/seed_catalog.py` holds an **opening balance** for each account as of 2022-12-31. Card opening balances are negative. The brokerage account has no transactions, so its balance stays its opening balance
- [ ] Every account's generated `balance` equals its opening balance plus the sum of all its seed transactions (everyday and scenario) up to 2026-10-31
- [ ] At every month-end from 2023-01-31 to 2026-10-31, Joint Checking, Joint Savings and the second user's checking have a running balance ≥ 0, and both credit cards have a running balance ≤ 0
- [ ] The running balance of each checking account stays at or below $25,000 at every month-end, so surplus cash moves to savings instead of piling up in checking
- [ ] Only transfer amounts and opening balances are tuned to meet these rules. Paycheck amounts and other everyday rows are not changed, because the hash test above forbids it. (Monthly net flow measured from the task 6 generator: Joint Checking about +$5,400, the second user's checking about +$4,300, so transfers are enough)
- [ ] **Replaces task 6's criterion:** task 6 said *"Every account has a fixed, plausible `balance` from the catalog, not computed from its transactions (transfers and card payments that would keep balances realistic arrive in task 7)."* That criterion is replaced by the ones above. Tests from task 6 that check fixed catalog balances (in `tests/unit/test_seed_generator.py` and `tests/integration/test_seed_db.py`) are changed to check the computed balances. This is an intended change, not a regression

### Task 6 criteria narrowed to everyday rows

Task 6's criteria still hold for everyday rows. These ones are now explicitly limited to everyday (non-`seed-scn-`) transactions, and their tests are changed to match:

- [ ] *"`merchant_raw` is always one of the merchant's catalog variants, or, for uncategorized transactions, a description from the catalog's short list of unknown merchants"*: everyday rows only (transfer and deposit descriptions are scenario rows)
- [ ] *"Between 3% and 8% of transactions are uncategorized … Every other transaction has both `category_id` and `merchant_id` set"*: computed over everyday rows only. Scenario rows are exempt, and transfer legs are uncategorized by design
- [ ] *"Between 2,000 and 6,000 transactions in total"* and every other task 6 criterion still apply to the whole data set unchanged, including `is_transfer` `false` on every row and `category_id` / `merchant_id` `NULL` together

### Manifest and documentation

- [ ] `SeedData` has a new field, `scenarios`: a mapping from scenario name to a frozen scenario object. Each object holds the scenario's name, a one-line description, the ids of all its transactions, its pairs as (outgoing id, incoming id), and whether each pair is expected to be a transfer (`true` for every pair above except `transfer_decoy`). Tests find scenarios by name (`generate_seed_data().scenarios["card_payment_alex"]`) and never write a scenario id literal
- [ ] Unit tests: every id in the manifest exists among the generated transactions; every `seed-scn-` transaction belongs to exactly one scenario; the two legs of every pair have equal and opposite amounts and sit on different accounts; the manifest is equal on two calls
- [ ] A new `_docs/seed-scenarios.md` has one row per scenario: name, what it is, accounts, dates and amounts (or how they are computed), the expected outcome (transfer or not), and the task that uses it (14 for all of these). It also explains how to look up a scenario from a test and the `seed-scn-` id format, and notes that task 60 adds the remaining scenarios
- [ ] A unit test checks that the scenario names in `_docs/seed-scenarios.md` and in the manifest are the same set, both ways
- [ ] The writer stays insert-only. It writes scenario transactions like any others and does not write the manifest to the database

### Existing development database

- [ ] If a seed account already exists in the database and its stored `balance` differs from the generated one (as on a database seeded by task 6), `make seed` still inserts the missing rows and exits 0. It also prints a warning naming the accounts and saying to reset the database volume and seed again. It never updates the balance

### Tests and checks

- [ ] Unit tests cover every rule under Scenario rows and ids, Scenarios, Balances and Manifest and documentation, without a database
- [ ] The integration test from task 6 that runs the writer twice still passes: the second run creates nothing, and stored rows (including computed balances and scenario transactions) equal the generator's output
- [ ] **The whole test suite passes** on a freshly migrated empty database, and on a database where `make migrate` then `make seed` twice was run with *this* task's code, in a Compose project other than the developer's (QA uses `budgeterqa`). A database seeded by task 6 is stale and must be reset first (see Constraints); the suite is not required to pass on it
- [ ] `make lint` passes, and CI is green on the pushed commit with the new tests passing, not skipped

### Documentation

- [ ] `_docs/plan.md` § 6: the `accounts` note says seed balances are an opening balance plus every seed transaction
- [ ] `_docs/plan.md` § 9: one line pointing to `_docs/seed-scenarios.md` as the list of scenarios tests can reference by name
- [ ] `_docs/tasks.md` task 14: "the seed scenarios" links to `_docs/seed-scenarios.md`

## Out of scope

- Refunds (same-month and cross-month), the Costco-style purchase for splitting, monthly subscriptions with a price increase, the semi-annual bill and large one-off purchases. Task 60
- Narrowing task 6's "amounts inside the merchant's range" and "each merchant appears with two or more raw values" criteria. Task 60, where refunds and new merchants first need it
- Linking tasks 15, 49, 50 and 51 to the scenario doc. Task 60
- Detecting transfers and card payments and setting `is_transfer`. Task 14
- A "Transfer" category or merchant for transfer legs. Task 13 or 14 decides
- Partial card payments (paying less than the full statement). Not planned: the household pays in full every month
- Exposing the manifest through the seed provider. Task 8 reuses the generator, and the manifest is test-only
- Shifting seed dates (including manifest dates) for demo mode. Task 53, whose description now says so
- Resetting the developer's database. The human does it once, after task 60 merges

## Constraints

- Stay inside `scripts/`, `tests/`, the new `_docs/seed-scenarios.md`, `_docs/plan.md` §§ 6 and 9, and the task 14 entry in `_docs/tasks.md`. No change to `src/budgeter/`, no migration, no change to the `Makefile` or `Dockerfile`
- No new dependencies. Use the standard library (`random`, `decimal`, `datetime`, `hashlib`) and SQLAlchemy 2.0
- The generator stays pure and deterministic, following task 6's rules: its own `random.Random` instances, no module-level `random`, `uuid`, `date.today()`, `datetime.now()` or environment input. The existing AST test must still pass
- Record the hash constant from the task 6 generator before changing any generator code, and say in the implementation notes how it was computed
- All data is made up. Account-number fragments in descriptions (`...4821`) are invented
- **Development database:** the engineer and QA never seed or reset the developer's database or volume. Check seeding end to end in a separate Compose project (QA uses `budgeterqa`) and tear it down afterwards, following `_docs/team/qa-engineer.md`. The developer's database, seeded by task 6, will show the balance warning until the human resets it. The human resets it once, after task 60 merges, because task 60 changes card payments and balances again
- Plan § 2 (household and ownership tags), § 6 (sign convention, negative card balances), § 7 (deduplicate on the provider's transaction ID), § 9 (tests load seed data through the writer in a rolled-back session) and § 11 (demo mode uses this seed)

## Implementation notes

**Hash constant, recorded first.** Before changing any generator code, I exported commit `3a08f43` with `git archive` into the scratchpad and ran its `generate_seed_data()`. The SHA-256 is over every transaction in output order. Each transaction contributes one line: `str()` of every `SeedTransaction` field in declaration order, joined by `\x1f` and ended with `\n`. The result is 2,417 transactions, `454ac045929ec5af8861dba93dde48f29f3c47e234a7e4f92c5c4a463947a02f`. `tests/unit/test_seed_scenarios.py` (`EVERYDAY_SHA256`) recomputes the hash the same way over the non-`seed-scn-` rows.

**What changed**
- `scripts/seed_scenarios.py` (new): the six scenarios, `SeedScenario`, `ScenarioPair` and `build_scenarios(everyday, months)`. It uses no randomness at all: the amounts and dates are fixed constants, and card payments are computed from the card's other rows. Delayed legs are listed in `DELAYED_LEGS`. There are four delayed pairs: Alex card 2023-09 (+2 days), joint→savings 2024-06-30 → 2024-07-01 (crosses the month), Sam→joint 2025-03 (+3 days) and Sam card 2026-02 (+1 day).
- `scripts/seed_catalog.py`: `SeedTransaction` moved here unchanged, beside the other seed dataclasses, so `seed_scenarios` can build rows without a circular import. `seed_generator` re-exports it, so existing imports still work. `SeedAccount.balance` became `opening_balance`, plus a `balance` that is `None` in the catalog and set by the generator.
- `scripts/seed_generator.py`: task 6's loop is now `_everyday_transactions()`, otherwise untouched. `generate_seed_data()` appends the scenario rows (sorted by date, then id) after the everyday rows, computes each balance as opening + sum, and returns the manifest in `SeedData.scenarios`. The manifest is a read-only `MappingProxyType`, and the field defaults to empty, so existing `SeedData(...)` calls still work.
- `scripts/seed_writer.py`: new read-only `stale_balances(session, data)`, which returns the names of seed accounts whose stored balance differs from the generated one. `write_seed` is unchanged apart from a shared `_seed_connection` helper. `scripts/seed.py` prints the warning to stderr after the counts and still exits 0.
- **Tuning.** Transfers are $7,800/month Joint Checking → Savings and $3,500/month Sam → Joint, plus the one-off $3,000 savings withdrawal. Task 6's fixed balances work unchanged as opening balances, so no opening balance needed tuning. Month-end ranges over the 46 months: Joint Checking $7,904–$12,683, Sam's Checking $1,032–$5,035, Joint Savings $32,691–$381,842 (rising, since surplus goes there), Alex's card −$2,004 to −$409, Sam's card −$1,624 to −$183.

**For the reviewer**
- The manifest's pairs are `ScenarioPair(outgoing, incoming, is_transfer)` objects: the (outgoing id, incoming id) pair plus its expected answer, in one frozen object instead of parallel tuples.
- A database seeded by task 6 has the same opening values as the generated balances only for the brokerage, so the warning names the other five accounts.
- Task 6 tests changed as the criteria require: computed balances instead of fixed ones; `merchant_raw`, the uncategorized share, savings rows and purchase accounts on everyday rows only. The signs and the unknown-merchant range are checked on everyday rows, and scenario signs are checked per pair.
- Integration tests fail on a stale task-6 database, which is expected (the criteria require a reset first).

**Verified** in Compose project `budgetereng` (ports 55432/58000, throwaway password), not the developer's stack:
- A task-6 database: migrated and seeded from an export of `3a08f43`. Then this task's `make seed` created 372 transactions (the scenario rows), printed the warning naming Joint Checking, Joint Savings, both cards and Sam's Checking, and exited 0. A second run created 0, warned again and exited 0. The stored balances were still task 6's values.
- After `docker compose -p budgetereng down -v` and `make migrate`: `make test` gave 225 passed, 0 skipped on the empty migrated DB.
- `make seed` twice: run 1 created 2/2/6/11/22/2789, run 2 created 0, exit 0, no warning. Every stored balance minus its stored transactions equals the opening balance. There are 372 `seed-scn-` rows, none with `is_transfer` true or notes.
- `make test` twice on the seeded DB: 225 passed each time. The md5 over all rows of the six seed tables was identical before and after.
- `make lint` passes. CI not checked (I don't push).
- Teardown: `docker compose -p budgetereng down -v --rmi local` removed container `budgetereng-db-1`, volume `budgetereng_db-data` and network `budgetereng_default`. The image `budgetereng-api:latest` was then removed by its exact name. The scratch export and env file were deleted. `budgeter-dev` (stopped containers, `budgeter-dev_db-data`) was not touched.

## QA verdict: PASS

Tested a fresh clone of `origin/task-07` at `a3df36c` in Compose project `budgeterqa` (ports 55433/58001, throwaway password, `.env` sourced into every command because the shell profile exports the dev `DATABASE_URL`). The developer's database (`budgeter-dev-db-1`, `budgeter-dev_db-data`) was never touched. Nothing in the code was changed.

### Scenario rows and ids
- [x] Scenarios in a new `scripts/seed_scenarios.py`; `generate_seed_data` still pure and returns one `SeedData` - PASS (code read; AST tests for the generator and the scenario module pass)
- [x] Every everyday transaction unchanged - PASS. Recomputed the hash myself from a `3a08f43` worktree: 2,417 rows, `454ac045…947a02f`, which equals `EVERYDAY_SHA256`. Also on the stale DB: md5 of the 2,417 non-`seed-scn-` rows after this branch's seed equals the md5 of task 6's rows. The scenario module uses no randomness
- [x] `seed-scn-` ids: name, month, unique, stable, never on everyday rows - PASS
- [x] Scenario rows follow plan § 6 and task 6 (provider, notes, cents, signs, date range) - PASS (DB: 372 `seed-scn-` rows)
- [x] Transfer and card-payment legs uncategorized, `is_transfer` false, bank-style descriptions - PASS

### Scenarios
- [x] `card_payment_alex` - PASS
- [x] `card_payment_sam` - PASS
- [x] Card payment amounts (previous month in full, opening balance in 2023-01, final balance = Oct 2026 net) - PASS
- [x] `transfer_joint_to_savings` - PASS ($7,800/month)
- [x] `transfer_sam_to_joint` crosses connections - PASS ($3,500/month)
- [x] `transfer_savings_withdrawal` - PASS ($3,000 on 2025-08-04)
- [x] Leg timing: 4 delayed pairs (+1 to +3 days), 2024-06-30 → 2024-07-01 crosses a month, none earlier - PASS
- [x] `transfer_decoy` (REI purchase on Sam's Checking, `MOBILE DEPOSIT REF 0042` on Joint Checking a day later, not a transfer) - PASS

### Balances
- [x] Opening balances in the catalog, cards negative, brokerage = opening - PASS
- [x] Balance = opening + all transactions - PASS (unit test; also stored balances after seeding: Joint Checking 12,034.55, Joint Savings 381,841.67, Sam's Checking 5,034.58, cards −846.16 / −748.17, brokerage 48,920.15)
- [x] Month-end running balances: cash ≥ 0, cards ≤ 0 - PASS
- [x] Checking ≤ $25,000 at every month-end - PASS
- [x] Only transfer amounts and opening balances tuned - PASS (hash test)
- [x] Task 6's fixed-balance criterion replaced, its tests changed to computed balances - PASS

### Task 6 criteria narrowed to everyday rows
- [x] `merchant_raw` catalog rule on everyday rows only - PASS
- [x] Uncategorized share on everyday rows only - PASS
- [x] Other task 6 criteria on the whole set (2,789 transactions, `is_transfer` false everywhere) - PASS

### Manifest and documentation
- [x] `SeedData.scenarios`: read-only mapping of frozen objects with name, description, ids, pairs, `is_transfer` - PASS
- [x] Manifest unit tests (ids exist, one scenario per row, equal and opposite legs on different accounts, stable) - PASS
- [x] `_docs/seed-scenarios.md` has a row per scenario, lookup example, id format, task 60 note - PASS
- [x] Doc/manifest name-set test - PASS
- [x] Writer insert-only, manifest not written - PASS (`stale_balances` only reads; AST test)

### Existing development database
- [x] Stale DB warns but still inserts - PASS. Reset the QA volume, ran `make migrate` + `make seed` with `3a08f43` code (2,417 transactions), then this branch's `make seed`: 372 created, 2,417 already existed, exit 0, stderr: "Warning: the stored balance of Joint Checking, Joint Savings, Alex's Credit Card, Sam's Checking, Sam's Credit Card differs from the generated seed balance … Balances are never updated. Reset the database volume, then run `make migrate` and `make seed` again." The account balances matched task 6's values exactly before and after (the brokerage was not named because its balance is the same in both)

### Tests and checks
- [x] Unit tests cover the rules without a database - PASS
- [x] Writer-twice integration test passes - PASS
- [x] Suite passes on an empty migrated DB and on a DB seeded twice with this code - PASS. Empty migrated DB: `make test` → 225 passed, 0 skipped. After `make seed` ×2 (run 1: 2/2/6/11/22/2789 created; run 2: 0 created, exit 0, no warning on stdout or stderr; md5 per table over all rows of users, connections, accounts, categories, merchants, transactions, raw_transactions, category_rules identical after run 1 and run 2): `make test` → 225 passed, 0 skipped, and the checksums were unchanged afterward
- [x] `make lint` passes - PASS ("All checks passed!", 69 files already formatted). CI on `a3df36c` (PR #8): `lint-and-test` success, 225 passed

### Documentation
- [x] plan § 6 `accounts` note - PASS
- [x] plan § 9 pointer to `_docs/seed-scenarios.md` - PASS
- [x] tasks.md task 14 links the scenario doc - PASS

No secrets, tokens or real financial data in the diff (`3a08f43..a3df36c`). No change to `src/`, migrations, `Makefile` or `Dockerfile`.

Tests: `make test` (with the QA `.env` sourced), 225 passed, 0 failed, 0 skipped, both on the empty migrated DB and on the seeded DB.

Cleanup: `docker compose -p budgeterqa down -v --rmi local` removed container `budgeterqa-db-1`, volume `budgeterqa_db-data` and network `budgeterqa_default`. It left the image `budgeterqa-api:latest` behind, so I removed it by its exact name. I also deleted the scratch clone, the `3a08f43` worktree inside it, and the helper files. `budgeter-dev-db-1` and `budgeter-dev_db-data` were not touched.
