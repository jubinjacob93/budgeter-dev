.PHONY: run lint test migrate seed

run:
	docker compose up --build

# Runs in a one-off api container, so it uses the DATABASE_URL Compose gives api (host db).
migrate:
	docker compose run --rm api alembic upgrade head

# Loads synthetic seed data; safe to run twice. Like migrate it uses api's DATABASE_URL,
# and --build rebuilds the image first so it always contains scripts/.
seed:
	docker compose run --rm --build api python scripts/seed.py

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest
