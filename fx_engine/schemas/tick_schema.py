"""Canonical tick-data schema used for exact TP/SL resolution.

MT5 tick data provides time_msc but no native sequence field. Sequence must be generated
by the ingestion layer in original MT5 return order, preserving same-millisecond ordering.
"""

TICK_SCHEMA = {
    "symbol": "string",
    "ts_utc": "timestamp[us]",
    "time_msc": "int64",
    "sequence": "int64",
    "bid": "float64",
    "ask": "float64",
    "last": "float64",
    "volume": "int64",
    "source": "string",
    "quality_flag": "string",
}
