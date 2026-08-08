"""Canonical Parquet storage helpers for M1, tick, and fetch metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, List

import pandas as pd


class ParquetStore:
    """Simple persistent storage layer for canonical data and fetch metadata."""

    def __init__(self, root_dir: str | Path):
        self.root = Path(root_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    def ensure_parent(self, file_path: str | Path) -> Path:
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def write_dataframe(self, dataframe: pd.DataFrame, file_path: str | Path) -> Path:
        path = self.ensure_parent(file_path)
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing cache file: {path}")
        dataframe.to_parquet(path, index=False)
        return path

    def read_dataframe(self, file_path: str | Path) -> pd.DataFrame:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Parquet file does not exist: {path}")
        return pd.read_parquet(path)

    def write_manifest(self, records: Iterable[dict], file_path: str | Path) -> Path:
        df = pd.DataFrame(list(records))
        return self.write_dataframe(df, file_path)

    def read_manifest(self, file_path: str | Path) -> pd.DataFrame:
        return self.read_dataframe(file_path)
