from pathlib import Path

import polars as pl

from xlr8.config import settings
from xlr8.models.models import Table


def resolve_path(table_path: str) -> Path:
    if not table_path.endswith(".csv"):
        table_path += ".csv"
    root = settings.root_dir.resolve()
    path = (root / table_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Table path escapes root_dir: {table_path}")
    return path


def load_table(table: Table) -> pl.DataFrame:
    path = resolve_path(table.path)
    if path.stat().st_size == 0:
        return pl.DataFrame()
    return pl.read_csv(path)
