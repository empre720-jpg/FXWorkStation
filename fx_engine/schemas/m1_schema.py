"""Canonical M1 market-data schema used for OHLC-based candidate filtering.

MT5 copy_rates_* bar "time" is the bar open time, not the bar close time.
The canonical application field is bar_open_time_utc and it must be timezone-aware UTC.
Compatibility aliases such as ts_utc may be normalized during ingestion.
"""

M1_SCHEMA = {
    "symbol": "string",
    "timeframe": "string",
    "bar_open_time_utc": "timestamp[us]",
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "volume": "int64",
    "source": "string",
    "quality_flag": "string",
}


def normalize_m1_record(record: dict) -> dict:
    """Normalize legacy MT5 field names to the canonical bar_open_time_utc field."""
    normalized = dict(record)
    if "bar_open_time_utc" not in normalized and "ts_utc" in normalized:
        normalized["bar_open_time_utc"] = normalized["ts_utc"]
    return normalized
