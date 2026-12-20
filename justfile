# Start the dev server
run:
    uv run uvicorn xlr8.app:app --reload

# Delete the database and the vault, then recreate an empty schema
reset:
    rm -rf data.db data.db-shm data.db-wal vault
    uv run alembic upgrade head

# Lint, format and type check
lint:
    uv run ruff check src main.py --fix
    uv run ruff format src main.py
    uv run ty check src main.py
