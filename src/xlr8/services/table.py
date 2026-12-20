import polars as pl

from xlr8.config import settings
from xlr8.models.models import Table


def load_table(table: Table) -> pl.DataFrame:
    root = settings.root_dir.resolve()
    path = (root / table.path).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Table path escapes root_dir: {table.path}")
    return pl.read_csv(path)
