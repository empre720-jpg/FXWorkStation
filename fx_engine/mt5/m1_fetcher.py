"""Fetch historical M1 bars from MT5 and normalize to the canonical M1 schema."""

from __future__ import annotations

import datetime as dt
from typing import Any, List

import MetaTrader5 as mt5
import pandas as pd

from fx_engine.mt5.connector import MT5Connector
from fx_engine.schemas.m1_schema import M1_SCHEMA, normalize_m1_record


def _normalize_datetime(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


def fetch_m1_history(
    connector: MT5Connector,
    symbol: str,
    start_utc: dt.datetime,
    end_utc: dt.datetime,
    timeframe: Any = None,
) -> List[dict]:
    """Fetch and normalize MT5 M1 bars to the canonical schema.

    The canonical schema field name is bar_open_time_utc.
    """
    start_utc = _normalize_datetime(start_utc)
    end_utc = _normalize_datetime(end_utc)

    if not connector.initialize():
        raise RuntimeError(f"MT5 initialization failed: {connector.last_error()}")

    if not connector.select_symbol(symbol):
        raise RuntimeError(f"Failed to select symbol {symbol}: {connector.last_error()}")

    tf = timeframe if timeframe is not None else 1
    rates = mt5.copy_rates_range(symbol, tf, start_utc, end_utc) if hasattr(__import__('MetaTrader5'), 'copy_rates_range') else None

    if rates is None:
        raise RuntimeError(f"No M1 data returned for {symbol}: {connector.last_error()}")

    frames = []
    for row in rates:
        if row is None:
            continue
        normalized = {
            "symbol": symbol,
            "timeframe": "M1",
            "bar_open_time_utc": pd.to_datetime(row[0], unit="s", utc=True),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": int(row[5]),
            "source": "MT5",
            "quality_flag": "ok",
        }
        for key in list(normalized.keys()):
            if key not in M1_SCHEMA:
                raise KeyError(f"Unexpected M1 field: {key}")
        if "bar_open_time_utc" not in normalized and "ts_utc" in normalized:
            normalized["bar_open_time_utc"] = normalized["ts_utc"]
        frames.append(normalize_m1_record(normalized))

    if not frames:
        raise ValueError(f"No valid M1 rows returned for {symbol}")

    frames = sorted(frames, key=lambda item: pd.Timestamp(item["bar_open_time_utc"]).value)
    return frames
