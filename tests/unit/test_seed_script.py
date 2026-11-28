"""Task 6: `scripts/seed.py` failure paths and isolation, without a real database."""

import ast
from pathlib import Path

import seed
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
