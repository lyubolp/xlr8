# xlr8

A spreadsheet replacement. Tables are CSV files under a root directory, tracked in a SQLite DB.

**Keep this file updated:** when you add or change modules, dependencies, conventions or setup, update this file in the same change.

## Stack

- Python 3.14, managed with `uv` (`uv add <pkg>`, `uv run ...`). Source in `src/` layout, package `xlr8`.
- Dev tools: ruff (lint + format, `ruff.toml` copied from pygrader: line length 120, isort, unused args, pep257 docstrings) and ty (type checking). pytest + httpx2 for tests.
- SQLAlchemy 2.x (typed `Mapped`/`mapped_column` style), Alembic, Pydantic + pydantic-settings, Polars, FastAPI.

## Layout

- `src/xlr8/db.py`: engine (`sqlite:///data.db`, relative to cwd), `SessionLocal`, declarative `Base`.
- `src/xlr8/config.py`: `Settings` (pydantic-settings, reads `.env` from cwd) and a module-level `settings` instance. Fields: `root_dir: Path` (required, env `ROOT_DIR`). Importing it fails if `ROOT_DIR` is unset.
- `src/xlr8/models/models.py`: ORM models.
  - `Table` (`tables`): `id` uuid4 PK, `version` str defaulting to the installed package version (`importlib.metadata.version("xlr8")`, refreshes after `uv sync`), `name`, `path` (both str; `path` is relative to `root_dir`), `columns` (JSON `{name: ColumnType value}` in CSV column order; the source of truth for column types since CSV has none. Reassign the dict, don't mutate it, or SQLAlchemy won't save it). `enums`: its `Enum`s, deleted with it.
  - `Enum` (`enums`): `id` uuid4 PK, `table_id` FK -> `tables.id` (`ondelete=CASCADE`), `table` relationship, `column_name`, `value` (both str), unique on (`table_id`, `column_name`, `value`). One row per allowed value of a column's enum; rows only exist for existing columns.
- `src/xlr8/services/`: business logic, plain functions.
  - `crud.py`: `create_table` (validates `path` via `resolve_path`, creates an empty CSV and parent dirs if missing, never overwrites an existing file, stores `infer_columns` types), `get_table`, `list_tables`, `update_table_name` (only name is updatable), `delete_table`. Functions take a `Session` and commit themselves.
  - `table.py`: `resolve_path(table_path) -> Path` appends `.csv` if missing, resolves against `root_dir` and raises `ValueError` if it escapes (incl. symlinks); use it for all file access. `get_columns(table) -> dict[str, ColumnType]`. `load_table(table) -> pl.DataFrame` reads the CSV with `table.columns` as `schema_overrides`; a 0-byte file returns an empty DataFrame. `infer_columns(table)` maps Polars-inferred dtypes to `ColumnType` via `DTYPES` (anything else, e.g. dates, -> str). `_cast(series, column_type)` is the single strict conversion used by `update_column` and `set_cell`: bool accepts only true/false/1/0 (any case, via str, since Polars can't cast str -> bool and would turn int 2 into true); float -> int with fractional values raises; enum casts to str and requires every non-null value to be in the allowed `values`; never silently loses data. Raises `InvalidOperationError`, callers turn it into `ValueError`. `parse_column("C") -> 2` parses Excel-style column letters (A-Z, case-insensitive). `parse_cell("C2") -> (2, 1)` parses cells: letter + row >= 1, 0-based result; row 1 is the first data row (the header isn't a row). Column CRUD, each takes a `Session`, writes the CSV, updates `table.columns`, commits and returns the DataFrame (`ValueError` on bad input): `add_column(session, table, column, name, column_type)` inserts an empty column at the given letter, shifting others right; `update_column(session, table, name, new_name=None, column_type=None)` renames and/or casts via `_cast`; `delete_column(session, table, name)` (also drops its enum values); `set_enum(session, table, name, values)` replaces a column's allowed values (deduped; the column must exist; fails if it's enum-typed and holds a dropped value); `get_enum(table, name)` returns them sorted (no order is stored). `update_column` renames carry the enum values along; `set_cell(session, table, cell, value)` converts value via `str` + `_cast` (so 1.5 -> int raises), `""`/`None` clears, rows past the end are padded with nulls.
- `src/xlr8/models/schemas.py`: Pydantic request/response schemas (`ColumnType` StrEnum `str`/`int`/`float`/`bool`/`enum` (enum is a string column restricted to its `Enum` values), mapped to Polars dtypes by `services.table.DTYPES`; `TableCreate`, `TableUpdate` name-only, `TableRead` with `from_attributes`, `TableRef`, `ColumnAdd`/`ColumnUpdate`/`ColumnDelete`/`EnumSet`/`CellSet` (extend `TableRef`), `Column` (`values` set for enum columns only), `TableData`).
- `src/xlr8/routes/`: FastAPI routers, one module per resource, thin wrappers over `services`.
  - `tables.py`: `/tables` — `POST` (201, 400 if path escapes `root_dir`), `GET` list, `GET /{id}`, `PATCH /{id}` (name only), `DELETE /{id}` (204). 404 on missing id.
  - `table.py`: `/table` — operations on a single table's contents. All are `POST` with `TableRef` (`{table_id}`) in the body.
    - All return `TableData` (`{columns: [{name, type}], rows}`, rows as lists). Errors via `_run`: 404 unknown id or missing file, 400 on service `ValueError`.
    - `POST /table/open`.
    - `POST /table/columns/add` (`column` letter, `name`, `type`), `/table/columns/update` (`name`, optional `new_name`, `type`), `/table/columns/delete` (`name`), `/table/enums/set` (`name`, `values`), `/table/cells/set` (`cell`, `value`: bool/str/int/float/null).
- `src/xlr8/static/`: PoC SPA (`index.html`, `app.css`, `app.js`, `icon.svg` favicon), plain HTML/CSS/JS, no framework or build step. Lists tables (`GET /tables`), renders the chosen one (`POST /table/open`), has an "add table" form (`POST /tables`), an "add column" form (column letter/name/type), per-column type select, rename (`prompt`) and delete (`confirm`) in the header, row numbers on the left, and editable cells (`contentEditable`; Enter/blur saves via `/table/cells/set`, Escape cancels; nulls show as empty). An extra empty row at the bottom lets you append rows. Every single-table op goes through `tableOp`, which re-renders from the returned `TableData`. Uses `textContent` only (no `innerHTML`) so cell values can't inject HTML.
- `src/xlr8/app.py`: `app = FastAPI()`, includes routers, then mounts `static/` at `/` (`html=True`). Keep the mount last so API routes take precedence. Run with `uv run uvicorn xlr8.app:app --reload` (see README).
- `db.get_session`: FastAPI dependency yielding a `SessionLocal()` session.
- `logo.svg` (repo root): full logo for the README; the icon part duplicates `static/icon.svg`, keep them in sync. Text is outlined Archivo Black (no font needed).
- `main.py` (repo root): empty. `[project.scripts] xlr8 = "xlr8:main"`.

## Migrations

- Alembic is set up (`alembic/`, `alembic.ini`, same `sqlite:///data.db`). Migrations: `62bd0dd20291` creates `tables`; `47aba213ddc2` adds `tables.columns`; `dbe34a800c47` creates `enums`. Generate with `uv run alembic revision --autogenerate -m ...`, review the file, apply with `uv run alembic upgrade head`. Only create migrations when asked.
- `alembic/env.py` imports `xlr8.models.models` so autogenerate sees the models. New model modules must be imported there too.

## Conventions

- Keep it minimal: plain functions, no speculative abstractions.
- Tests: pytest (`just test`). One test module per source module: `tests/services/test_<service>.py` unit-tests `services/<service>.py`, `tests/functional/test_<routes>.py` hits `routes/<routes>.py` via `TestClient` (needs the `httpx2` dev dep). Subdirs have `__init__.py` so same-named modules don't clash. `tests/conftest.py` fixtures: `root` (autouse, monkeypatches `settings.root_dir` to `tmp_path`), `session` (in-memory SQLite, `StaticPool`), `client` (overrides `get_session` with `session`). `tests/services/conftest.py` has `make_table(csv) -> Table`, `tests/functional/conftest.py` has `create(path="t") -> dict` (POSTs `/tables`). Add tests for new service functions and routes; tests are linted too, so they need docstrings. Put temp files in a scratch dir, not the repo.
- `justfile`: `just run` (uvicorn with reload), `just lint` (ruff check --fix, ruff format, ty check over `src tests main.py`; `alembic/` is excluded for now), `just test`, `just reset` (deletes `data.db*` and `vault/`, re-runs migrations). Destructive: never run `reset` on the real repo to test it.
- Local `.env` uses `ROOT_DIR=./vault`.
- `.env`, `data.db` and `vault` are gitignored; keep it that way.
