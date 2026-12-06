# 6. Generate seed data: accounts and transactions

Depends on: 5

## Goal

`make seed` fills a migrated database with a realistic, made-up household: two users, each with their own `seed` connection, checking, savings, credit card and brokerage accounts, and 3+ years of everyday transactions with messy merchant descriptions, temporary categories and merchants, and a small uncategorized share. The generator is deterministic, so every run produces the same data and running the seed a second time changes nothing. The whole test suite passes on a database with or without seed data. Holdings are not part of this task: the brokerage account has a balance only. Task 8's seed provider emits holdings in memory and task 9 creates the `holdings` table.

## Acceptance criteria

### Files and command

- [ ] The seed code lives in `scripts/`:
  - `scripts/seed.py`: the entry point (run with `python scripts/seed.py`), which builds the engine from `DATABASE_URL` (via `budgeter.core.config`) and calls the writer
  - `scripts/seed_catalog.py`: the one constants file holding the temporary categories (name and `group_name`), the merchants (normalized name, category, `merchant_raw` variants, amount range) and the account list. Task 13 replaces the category list here, in one place
  - The generator is a pure function (fixed inputs in, plain Python data out, no database access), kept separate from the writer, which takes a SQLAlchemy `Session` and saves that data. Task 8 reuses the generator for the seed provider
- [ ] `make seed` runs `docker compose run --rm --build api python scripts/seed.py`, so it always rebuilds the `api` image first and, like `make migrate`, uses the `DATABASE_URL` Compose gives the `api` service and works for any Compose project (`COMPOSE_PROJECT_NAME=budgeterqa make seed`). `seed` is added to `.PHONY`. The `Dockerfile` copies `scripts/` into the `api` image
- [ ] The seed runs only when someone types `make seed` (or runs the script). Nothing else calls it: not the API on startup, not `make run`, `make migrate` or `make test`, and no test or fixture runs `scripts/seed.py` or commits seed rows to the database. Loading seed data on startup is `DEMO_MODE` (task 53)
- [ ] On success the script prints, for each table, how many rows it created and how many already existed, and exits 0
- [ ] The whole seed runs in one database transaction. If any step fails, nothing is saved and the script exits non-zero
- [ ] On a database that has not been migrated (tables missing), the script exits non-zero with a message that says to run `make migrate`, and writes nothing. On an unreachable database it exits non-zero with a clear message

### Household: users, connections and accounts

- [ ] Two users with made-up names and emails on a domain that tests never use (for example `alex@seed.budgeter.test` and `sam@seed.budgeter.test`, all lower case). Their `password_hash` is a fixed placeholder that is not a real hash and cannot be used to log in. Task 16 decides how seed users get a password
- [ ] Each user has exactly one connection with `provider` `seed`, `status` `active` and `encrypted_token` `NULL`. The existing `Provider` enum already has `seed`, so no migration is needed
- [ ] Accounts, all in `USD`, with stable `provider_account_id` values starting with `seed-`:

  | Connection | Account | `type` | `owner_tag` |
  |---|---|---|---|
  | first user | Joint Checking | `checking` | `joint` |
  | first user | Joint Savings | `savings` | `joint` |
  | first user | first user's credit card | `credit_card` | `mine` |
  | first user | first user's brokerage | `brokerage` | `mine` |
  | second user | second user's checking | `checking` | `mine` |
  | second user | second user's credit card | `credit_card` | `mine` |

  Joint accounts sit under the first user's connection. No account is tagged `partner`, because each user's own accounts are under their own connection
- [ ] Every account has a fixed, plausible `balance` from the catalog, not computed from its transactions (transfers and card payments that would keep balances realistic arrive in task 7). Credit card balances are negative (money owed), matching the transaction sign convention. The brokerage account has a balance and no transactions and no holdings

### Categories and merchants

- [ ] The catalog has temporary categories, each with a `group_name`, covering at least groceries, dining, gas, shopping, paycheck income and savings interest (for example `Groceries` / `Food & Dining`, `Paycheck` / `Income`). No category name, group name or merchant name starts with `Test` (tests use that prefix, see Tests below)
- [ ] The catalog has 15–30 merchants with clean normalized names, each mapped to one category. Real store and chain names are fine; people and employers are made up
- [ ] Every merchant has at least two `merchant_raw` variants that a normalizer would map to it, and together the variants include each of these kinds of noise: a store or terminal number (`#1234`), a card or processor prefix (`SQ *`, `TST*`, `POS `), a trailing city and state, and a change of case or punctuation (for example `SAFEWAY #1234 SEATTLE WA`, `SAFEWAY STORE 0567`, `Safeway`). Tasks 12 and 28 rely on these
- [ ] The writer creates the catalog's categories and merchants. If a category or merchant with the same name already exists, it is reused and left unchanged

### Transactions

- [ ] Dates fall in a fixed range, 2023-01-01 to 2026-10-31 inclusive (46 months), and do not depend on the day the seed runs
- [ ] Between 2,000 and 6,000 transactions in total. Every calendar month in the range has at least one transaction in each of groceries, dining, gas and shopping, and at least one paycheck for each user
- [ ] Paychecks for the first user go to Joint Checking, the second user's to their own checking. Savings gets a small monthly interest deposit. Purchases are spread over both credit cards and both checking accounts
- [ ] Signs follow plan § 6: purchases are negative, paychecks and interest are positive. No amount is zero. Amounts are `Decimal` with two decimal places, generated from integer cents (never floats), and each merchant's amounts stay inside its catalog range
- [ ] `merchant_raw` is always one of the merchant's catalog variants, or, for uncategorized transactions, a description from the catalog's short list of unknown merchants. Each merchant appears with at least two distinct `merchant_raw` values in the generated data
- [ ] Between 3% and 8% of transactions are uncategorized: `category_id` and `merchant_id` are both `NULL`. Some of them use a known merchant's raw variant (so task 29 can find similar categorized ones), and some use an unknown-merchant description. Every other transaction has both `category_id` and `merchant_id` set, and the category is the merchant's category (tasks 13 and 29 rely on this split)
- [ ] `provider` is `seed`, `is_transfer` is `false` and `notes` is `NULL` on every seed transaction
- [ ] Every `provider_txn_id` starts with `seed-`, is unique, and is the same on every run for the same transaction

### Determinism and idempotency

- [ ] The generator uses its own `random.Random(<fixed seed>)` instance. It does not call `random.seed()`, the module-level `random` functions, `uuid4`, `date.today()` or `datetime.now()`, and its output does not depend on the environment
- [ ] Calling the generator twice in one process returns equal output
- [ ] Running the seed twice in a row against the same database: the second run creates no rows, reports every row as already existing, and leaves every row in `users`, `connections`, `accounts`, `categories`, `merchants` and `transactions` exactly as it was, including ids and `created_at`. Rows are matched by their natural keys: user `email`, the user's `seed` connection, `(connection_id, provider_account_id)`, category `name`, merchant `normalized_name` and `(provider, provider_txn_id)`
- [ ] The writer only inserts missing rows. It never updates or deletes an existing row, so edits made to seed rows after seeding survive a re-run, and rows the seed did not create are never touched
- [ ] Nothing is written to `raw_transactions` or `category_rules`

### Tests

- [ ] Unit tests (no database) check the generator against every rule under Household, Categories and merchants, and Transactions above, plus determinism. The tests import the code in `scripts/` (for example by adding `pythonpath` to the pytest config); no new dependency is added
- [ ] An integration test runs the writer twice inside the existing rolled-back `db_session` fixture and checks that the second run creates nothing and that the seed rows match the generator's output. It must not assume an empty database: it checks that the second run adds zero rows, or compares row counts before and after a run, and never asserts an absolute row count. It passes whether or not the database already holds seed data. No seed rows are left behind: `connections` and `accounts` are added to `CHECKED_TABLES` in `tests/integration/conftest.py`
- [ ] `tests/integration/test_models_db.py::test_query_by_owner_tag_across_two_users` filters every query to the connections it created, so accounts from seed data (or any other rows) do not change its result
- [ ] The tests in `tests/integration/test_transactions_db.py` that create named categories, merchants and rules (today `Groceries`, `Coffee`, `Snacks`, the `Food` group and `Blue Bottle`) use names starting with `Test` (for example category `Test Coffee` in group `Test Food`, merchant `Test Blue Bottle` / `test blue bottle`), so they do not collide with seed categories and merchants on the unique `name` / `normalized_name` constraints or on the `group_name == "Food"` query. Each test still checks the same behaviour as before
- [ ] **The whole test suite passes on a database that already has seed data:** in a Compose project other than the developer's (QA uses `budgeterqa`), `make migrate`, then `make seed` twice, then `make test` with that stack's `DATABASE_URL` exported passes and runs the integration tests. Running `make test` again after that also passes
- [ ] On a freshly migrated empty database `make test` also passes, and the CI run for the pushed commit is green with the new tests passing, not skipped
- [ ] `make lint` passes, including on `scripts/`

### Documentation

- [ ] `_docs/plan.md` § 6: the `accounts` note says credit card and loan balances are negative (money owed); the `holdings` row says the table is created in task 9
- [ ] `_docs/plan.md` § 9: integration tests run against the development database and must pass with or without seed data; integration tests must pass with or without seed data in the database; a test that needs seed data loads it itself through the writer inside a rolled-back session and never depends on make seed having been run; a separate test database is optional task 59
- [ ] `README.md` mentions `make seed` (after `make migrate`) and that it is safe to run twice

## Out of scope

- Investment holdings: the seed provider emits a few in memory in task 8, and task 9 creates the `holdings` table with a migration and stores them
- Special scenarios (subscriptions with a price increase, a semi-annual bill, transfers between accounts, credit card payments, refunds, large one-off purchases, a Costco-style purchase for splitting). Task 7
- The real starting category list and category rules. Task 13 replaces the temporary list in `scripts/seed_catalog.py`
- Merchant normalization and linking imported transactions to merchants. Task 12
- Raw payloads in `raw_transactions` and loading the seed through the ingestion pipeline. Tasks 8 and 9
- Login passwords for the seed users. Task 16
- Loading seed data on startup in demo mode. Task 53
- Removing old seed rows when the catalog changes. For now, reset the database volume and seed again
- A separate test database, so tests never touch the development database. Optional task 59

## Constraints

- Stay inside `scripts/`, `tests/`, `Makefile`, `Dockerfile`, `pyproject.toml` (pytest config only), `README.md` and `_docs/plan.md` §§ 6 and 9. No change to `src/budgeter/` models and no migration
- No new dependencies. Use the standard library (`random`, `decimal`, `datetime`) and SQLAlchemy 2.0
- All data is made up. No real names, emails, account numbers or financial data. No secrets; the database URL comes only from `DATABASE_URL`
- Seed data runs against the development database only when the human types `make seed`. The engineer and QA never seed the developer's database or volume. To check seeding end to end, use a separate Compose project on other ports (QA uses `budgeterqa`; the engineer may use a throwaway project) and tear it down with `-p <project>` afterwards, following the cleanup rules in `_docs/team/qa-engineer.md`
- `make seed` must rebuild the `api` image before running (for example with `docker compose run --build`), so a stale image without `scripts/` can never be used (see the stale-image note in task 4)
- Plan § 2 (household model and ownership tags), § 6 (data model, sign convention, `owner_tag` relative to the connection's user), § 7 (deduplicate on the provider's transaction ID) and § 11 (demo mode uses this seed later)

## Implementation notes

**Files**
- `scripts/seed_catalog.py`: every constant (users, accounts and balances, the 11 temporary categories, 22 merchants with raw variants and signed amount ranges, paycheck/interest schedule, monthly purchase counts, unknown-merchant descriptions, date range).
- `scripts/seed_generator.py`: `generate_seed_data(random_seed=20230101) -> SeedData`, a pure function returning frozen dataclasses (`SeedUser`, `SeedAccount`, `SeedCategory`, `SeedMerchant`, `SeedTransaction`). It does no DB access; the one `seed` connection per user is implied by `SeedData.users`. Task 8 can reuse it as is.
- `scripts/seed_writer.py`: `write_seed(session, data) -> {table: TableCount(created, existing)}`. Insert-only, matched on the natural keys in the criteria; flushes only, never commits. Transactions use one bulk `insert()`.
- `scripts/seed.py`: `run(engine)` checks reachability, then that the six tables exist, then writes everything in one `Session.begin()` block. Exit 1 with a message (the URL is never printed) on unreachable / unmigrated / SQL errors.
- `Makefile` (`seed` target, `.PHONY`), `Dockerfile` (`COPY scripts ./scripts`), `pyproject.toml` (`pythonpath = ["scripts"]` for pytest only). Removed `scripts/.gitkeep`.

**Output of the current catalog:** 2,417 transactions over 46 months, 4.96% uncategorized (alternating known-merchant variants and unknown descriptions), ids `seed-YYYY-MM-NNNN` (sequence within the month after a stable date sort). If tasks 7 or 13 change the catalog or generator, the ids of later transactions in a month can shift; per Out of scope, reset the volume and reseed.

**Tests**
- `tests/unit/test_seed_generator.py`: every Household / Categories and merchants / Transactions rule; determinism by equal calls, a subprocess with a different `PYTHONHASHSEED` and `TZ`, and an AST check that only `random.Random` is used (no module-level `random`, `uuid`, `today`, `now`, `os`).
- `tests/unit/test_seed_script.py`: unmigrated DB (empty in-memory SQLite, built into SQLAlchemy) and unreachable DB (port 1) exit non-zero; the Makefile/Dockerfile lines; no other Make target, `src/` or test module imports or runs the seed.
- `tests/integration/test_seed_db.py`: writer twice in `db_session` (second run creates 0; stored rows equal the generator's output; counts compared as deltas only), rerun keeps every column and user edits, existing same-name category/merchant reused untouched, non-seed rows untouched, `raw_transactions`/`category_rules` unchanged, and a failing last step inside a savepoint leaves nothing from earlier steps.
- `CHECKED_TABLES` now includes `connections` and `accounts`; the owner-tag test filters to its own connections; `test_transactions_db.py` names now start with `Test`.
- I deliberately did **not** add an integration test that calls `seed.run()` on the real DB (even with failing data), because the criteria say no test runs `scripts/seed.py` against the database. The script's single transaction is the `Session.begin()` block in `run()`; the writer never commits.

**Verified** in a throwaway Compose project `budgetereng` (ports 55432/58000, torn down with `docker compose -p budgetereng down -v --rmi local` afterwards):
- `make seed` on an unmigrated DB: "Run `make migrate` first", exit non-zero.
- `make migrate`, `make seed` twice: run 1 created 2/2/6/11/22/2417, run 2 created 0 and reported all as existing; exit 0 both times. An md5 over every row of the six tables was identical before and after a further run.
- `make test` twice against the seeded DB: 190 passed, 0 skipped, rows still identical afterwards. Also 190 passed on a freshly migrated empty DB.
- Unreachable host from inside the image: "Cannot reach the database (OperationalError)", exit 1.
- `make lint` passes. CI on the pushed commit not checked (I don't push).

**For the reviewer:** Ruff sorts `seed_*` imports as third-party (they are not under `src/`); changing that would need `[tool.ruff]` config, outside this task's allowed `pyproject.toml` scope.

## QA verdict: PASS

Tested `06b186c` in a fresh clone of `origin/task-06` (scratchpad), in Compose project `budgeterqa` on ports 55433/58001, with a QA-only `.env`. The developer's stack (`budgeter-dev`) stayed stopped throughout and was never seeded.

### Files and command
- [x] Seed code in `scripts/` (`seed.py`, `seed_catalog.py`, pure `seed_generator.py`, `seed_writer.py` taking a `Session`) - PASS
- [x] `make seed` = `docker compose run --rm --build api python scripts/seed.py`, `seed` in `.PHONY`, Dockerfile copies `scripts/`; worked with `COMPOSE_PROJECT_NAME=budgeterqa` - PASS
- [x] Seed runs only by hand: grep shows no caller in `src/`, Make targets or fixtures; integration tests call only the writer inside the rolled-back `db_session` - PASS
- [x] On success prints created / already existed per table, exit 0 - PASS
- [x] One transaction (`Session.begin()` in `run()`, writer only flushes; savepoint failure test passes) - PASS
- [x] Unmigrated DB: `make seed` printed "The database is not migrated (missing tables: users, connections, accounts, categories, merchants, transactions). Run `make migrate` first.", exit 1 (make exit 2); the DB still had 0 tables. Unreachable DB (port 1): "Cannot reach the database (OperationalError). Is it running?", exit 1 - PASS

### Household
- [x] Users `alex@seed.budgeter.test`, `sam@seed.budgeter.test`, `password_hash` `!seed-user-no-login` - PASS
- [x] One `seed` / `active` connection per user, `encrypted_token` NULL - PASS
- [x] 6 accounts as in the table, all USD, `seed-` ids, owner tags joint/joint/mine/mine/mine/mine, joint accounts under Alex - PASS
- [x] Fixed balances; both cards negative (-1236.48, -642.19); brokerage 48920.15 with 0 transactions - PASS

### Categories and merchants
- [x] 11 categories with groups incl. Groceries, Restaurants, Gas, Shopping, Paycheck, Savings Interest; no `Test` prefix (unit tested) - PASS
- [x] 22 merchants; each merchant's transactions use exactly one category (SQL check: 0 violations) - PASS
- [x] Raw variants with all four noise kinds; every merchant has >= 2 distinct `merchant_raw` in the data (SQL: 0 violations) - PASS
- [x] Existing categories/merchants reused untouched (integration test) - PASS

### Transactions
- [x] Dates 2023-01-01 to 2026-10-31 - PASS
- [x] 2,417 transactions; Groceries, Restaurants, Gas, Shopping and Paycheck present in all 46 months for both users - PASS
- [x] Paychecks to Joint Checking and Sam's Checking, interest to Joint Savings every month; purchases on all 4 card/checking accounts - PASS
- [x] Purchases negative, income positive, no zero amounts, two-decimal values - PASS
- [x] `merchant_raw` from catalog (unit tested) - PASS
- [x] 4.96% uncategorized; `category_id`/`merchant_id` NULL together in every row - PASS
- [x] `provider` seed, `is_transfer` false, `notes` NULL on all rows - PASS
- [x] 2,417 distinct `seed-` `provider_txn_id`s; identical across runs (checksums) - PASS

### Determinism and idempotency
- [x] Own `random.Random`, no clock/uuid/env (unit + AST test) - PASS
- [x] Generator returns equal output twice - PASS
- [x] `make migrate`, `make seed` twice: run 1 created 2/2/6/11/22/2417; run 2 created 0 and reported all as existing. md5 over every row (`row::text`) of users, connections, accounts, categories, merchants and transactions was identical after run 1, after run 2 and after two `make test` runs - PASS
- [x] Insert-only; edits and non-seed rows survive (integration tests) - PASS
- [x] `raw_transactions` and `category_rules` hold 0 rows after seeding - PASS

### Tests
- [x] Generator unit tests, `pythonpath = ["scripts"]`, no new dependency - PASS
- [x] Writer-twice integration test with delta counts; `connections`/`accounts` in `CHECKED_TABLES` - PASS
- [x] Owner-tag test filters to its own connections - PASS
- [x] `test_transactions_db.py` names use the `Test` prefix - PASS
- [x] Seeded stack: `make test` with `DATABASE_URL` set to the QA DB passed twice, 190 passed each time, 0 skipped, 62 integration tests - PASS
- [x] Empty migrated DB (after `docker compose -p budgeterqa down -v`, `make migrate`): `make test` 190 passed. CI on `06b186c`: success, 190 passed, nothing skipped - PASS
- [x] `make lint`: all checks passed, 65 files formatted - PASS

### Documentation
- [x] plan § 6 (negative card/loan balances; holdings created in task 9), § 9 (integration tests with or without seed data; tests load seed data themselves; task 59 optional), README `make seed` after `make migrate`, safe twice - PASS

### Other checks
- No secrets, `.env`, keys or real financial data committed; all seed data is made up. No changes under `src/` and no migration.
- The one pytest warning is a Starlette `httpx` deprecation from FastAPI's test client, not from this task.
- Gap, not a failure: no test runs `seed.run()` against Postgres with a failure partway through (the criteria forbid running the script against the DB from tests). Rollback is covered only by the writer savepoint test and by reading `run()`.

Tests: `make test` (with `DATABASE_URL=postgresql://…@localhost:55433/budgeter`), 190 passed, 0 failed, 0 skipped. Run twice on the seeded DB and once on the empty migrated DB. `make lint` passed.

Cleanup (after writing this verdict): `docker compose -p budgeterqa down -v --rmi local` removed container `budgeterqa-db-1`, volume `budgeterqa_db-data` and network `budgeterqa_default`. It left the image, so `budgeterqa-api:latest` was removed by its exact name. The scratch clone `/tmp/claude-1000/s/414115253859/scratchpad/qa-task06` was deleted. Not touched: `budgeter-dev` containers (still stopped), volume `budgeter-dev_db-data`, images `budgeter-dev-api` and `budgeter-api-test`.
