"""Trade-result schema used for resolved backtest records.

Trade-dependent fields such as ambiguity and tick-resolver status belong here rather than
in canonical market-data schemas.
"""

TRADE_RESULT_SCHEMA = {
    "trade_id": "string",
    "strategy_id": "string",
    "symbol": "string",
    "side": "string",
    "entry_time_utc": "timestamp[us]",
    "entry_price": "float64",
    "entry_execution_price": "float64",
    "tp": "float64",
    "sl": "float64",
    "exit_time_utc": "timestamp[us]",
    "exit_price": "float64",
    "exit_reason": "string",
    "resolution_source": "string",
    "resolution_status": "string",
    "bar_resolution": "string",
    "tick_window_start_utc": "timestamp[us]",
    "tick_window_end_utc": "timestamp[us]",
    "pnl": "float64",
    "volume": "float64",
    "is_valid": "bool",
    "quality_flag": "string",
}
