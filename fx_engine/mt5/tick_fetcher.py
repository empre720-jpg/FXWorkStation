"""Fetch MT5 historical ticks and normalize them to the canonical tick schema."""

from __future__ import annotations

import datetime as dt
from typing import List

import MetaTrader5 as mt5
import pandas as pd

from fx_engine.execution.execution_logic import generate_tick_sequence
from fx_engine.mt5.connector import MT5Connector
from fx_engine.schemas.tick_schema import TICK_SCHEMA


def _normalize_datetime(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


def _read_mt5_field(row, field_name: str, fallback_index: int | None = None, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(field_name, default)
    if hasattr(row, dtype := "dtype") and getattr(row.dtype, "names", None) is not None:
        names = row.dtype.names
        if field_name in names:
            return row[field_name]
    if hasattr(row, "_asdict"):
        item = row._asdict()
        if field_name in item:
            return item[field_name]
    if fallback_index is not None and isinstance(row, (list, tuple)) and fallback_index < len(row):
        return row[fallback_index]
    return default


def fetch_tick_history(
    connector: MT5Connector,
    symbol: str,
    start_utc: dt.datetime,
    end_utc: dt.datetime,
) -> List[dict]:
    """Fetch MT5 historical ticks and generate a sequence in original MT5 return order."""
    start_utc = _normalize_datetime(start_utc)
    end_utc = _normalize_datetime(end_utc)

    if not connector.initialize():
        raise RuntimeError(f"MT5 initialization failed: {connector.last_error()}")

    if not connector.select_symbol(symbol):
        raise RuntimeError(f"Failed to select symbol {symbol}: {connector.last_error()}")

    ticks = mt5.copy_ticks_range(symbol, start_utc, end_utc, mt5.COPY_TICKS_ALL)
    if ticks is None:
        raise RuntimeError(f"No tick data returned for {symbol}: {connector.last_error()}")

    normalized = []
    for row in ticks:
        if row is None:
            continue
        time_msc = int(_read_mt5_field(row, "time_msc", default=0) or 0)
        if time_msc == 0:
            time_msc = int(_read_mt5_field(row, "time", fallback_index=0, default=0) * 1000)
        rec = {
            "symbol": symbol,
            "ts_utc": pd.to_datetime(time_msc, unit="ms", utc=True),
            "time_msc": time_msc,
            "sequence": 0,
            "bid": float(_read_mt5_field(row, "bid", fallback_index=1, default=0.0)),
            "ask": float(_read_mt5_field(row, "ask", fallback_index=2, default=0.0)),
            "last": float(_read_mt5_field(row, "last", fallback_index=3, default=0.0)),
            "volume": int(_read_mt5_field(row, "volume", fallback_index=4, default=0)),
            "source": "MT5",
            "quality_flag": "ok",
        }
        for key in list(rec.keys()):
            if key not in TICK_SCHEMA:
                raise KeyError(f"Unexpected tick field: {key}")
        normalized.append(rec)

    generated = generate_tick_sequence(normalized)
    generated = sorted(generated, key=lambda item: (int(item["time_msc"]), int(item["sequence"])))
    return generated
