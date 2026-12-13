"""Tasks 6 and 7: `scripts/seed.py` failure paths, warnings and isolation, without a database."""

import ast
from pathlib import Path

import seed
from seed_writer import SEED_TABLES, TableCount
from sqlalchemy import create_engine

from budgeter.core.database import build_engine

ROOT = Path(__file__).resolve().parents[2]


def test_unmigrated_database_exits_non_zero_and_says_run_make_migrate(capsys):
    # An empty in-memory SQLite database has none of the tables.
    engine = create_engine("sqlite://")

    assert seed.run(engine) != 0

    err = capsys.readouterr().err
    assert "make migrate" in err
    with engine.connect() as conn:
        assert conn.exec_driver_sql("select count(*) from sqlite_master").scalar_one() == 0


def test_unreachable_database_exits_non_zero_without_printing_the_url(capsys):
    engine = build_engine("postgresql://seeduser:not-a-real-password@127.0.0.1:1/nothing")

    assert seed.run(engine) != 0

    captured = capsys.readouterr()
    assert "Cannot reach the database" in captured.err
    assert "not-a-real-password" not in captured.err + captured.out
    engine.dispose()


def test_make_seed_rebuilds_the_api_image_and_runs_the_script():
    makefile = (ROOT / "Makefile").read_text()
    assert "\tdocker compose run --rm --build api python scripts/seed.py\n" in makefile
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    assert "seed" in phony.split()
    assert "COPY scripts ./scripts" in (ROOT / "Dockerfile").read_text()


def test_nothing_else_runs_the_seed():
    makefile = (ROOT / "Makefile").read_text()
    recipes = {}
    target = None
    for line in makefile.splitlines():
        if line and not line.startswith(("\t", "#", ".")) and ":" in line:
            target = line.split(":")[0]
        elif line.startswith("\t") and target:
            recipes.setdefault(target, []).append(line)
    assert [t for t, lines in recipes.items() if any("seed" in x for x in lines)] == ["seed"]
    for path in [*(ROOT / "src").rglob("*.py"), *(ROOT / "tests").rglob("*.py")]:
        tree = ast.parse(path.read_text())
        imported = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        } | {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        if path.name != "test_seed_script.py":
            assert "seed" not in imported, path
        assert "scripts/seed.py" not in path.read_text() or path.name.startswith("test_seed"), path


# Task 7: a database seeded by an older version keeps its stored balances.


def test_stale_balance_warning_names_the_accounts_and_says_to_reset():
    message = seed.stale_balance_warning(["Joint Checking", "Sam's Credit Card"])
    assert "Joint Checking" in message and "Sam's Credit Card" in message
    assert "volume" in message and "make seed" in message


def test_stale_balances_print_a_warning_and_still_exit_0(monkeypatch, capsys):
    # Empty tables with the seed's names, so the migration check passes; the writer and
    # the balance check are replaced, so nothing here needs the real schema.
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for table in SEED_TABLES:
            conn.exec_driver_sql(f"create table {table} (id integer)")
    counts = {table: TableCount(existing=1) for table in SEED_TABLES}
    monkeypatch.setattr(seed, "write_seed", lambda session, data: counts)
    monkeypatch.setattr(seed, "stale_balances", lambda session, data: ["Joint Checking"])

    assert seed.run(engine) == 0

    captured = capsys.readouterr()
    assert "transactions: 0 created, 1 already existed" in captured.out
    assert seed.stale_balance_warning(["Joint Checking"]) in captured.err


def test_no_warning_when_balances_match(monkeypatch, capsys):
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for table in SEED_TABLES:
            conn.exec_driver_sql(f"create table {table} (id integer)")
    monkeypatch.setattr(seed, "write_seed", lambda session, data: {})
    monkeypatch.setattr(seed, "stale_balances", lambda session, data: [])

    assert seed.run(engine) == 0
    assert "Warning" not in capsys.readouterr().err
