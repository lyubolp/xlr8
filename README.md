<img src="logo.svg" alt="xlr8" width="400">

# xlr8

I'm tired of spreadsheets. So I will make my own software for it.

## Running

Create a `.env` in the repo root with the directory your CSV files live in:

```
ROOT_DIR=/path/to/your/csvs
```

Apply migrations and start the server:

```
uv run alembic upgrade head
just run
```

`just reset` deletes the database and the `vault` directory and recreates an empty schema.

Then open http://localhost:8000 for the UI, or http://localhost:8000/docs for the API.

## Formulas

See [docs/formulas.md](docs/formulas.md) for the syntax.
