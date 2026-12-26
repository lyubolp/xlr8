# Start the dev server
run:
    uv run uvicorn xlr8.app:app --reload

# Delete the database and the vault, then recreate an empty schema
reset:
    rm -rf data.db data.db-shm data.db-wal vault
    uv run alembic upgrade head

# Lint, format and type check
lint:
    uv run ruff check src tests main.py --fix
    uv run ruff format src tests main.py
    uv run ty check src tests main.py

# Run the test suite
test:
    uv run pytest

# Regenerate docs/openapi.json from the FastAPI app
openapi:
    uv run python -c 'import json, pathlib; from xlr8.app import app; pathlib.Path("docs/openapi.json").write_text(json.dumps(app.openapi(), indent=2) + "\n")'
