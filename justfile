# Start the dev server
run:
    uv run uvicorn xlr8.app:app --reload

# Delete the database and the vault, then recreate an empty schema
reset:
    rm -rf data.db data.db-shm data.db-wal vault
    uv run alembic upgrade head
