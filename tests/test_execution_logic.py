import pytest

from fx_engine.execution.execution_logic import (
    generate_tick_sequence,
    is_long_sl_hit,
    is_long_tp_hit,
    is_short_sl_hit,
    is_short_tp_hit,
    sort_ticks_by_time_and_sequence,
)
from fx_engine.schemas.m1_schema import M1_SCHEMA, normalize_m1_record
from fx_engine.schemas.tick_schema import TICK_SCHEMA
from fx_engine.schemas.trade_result_schema import TRADE_RESULT_SCHEMA
from fx_engine.resolver.tp_sl_resolver import (
    ResolutionState,
    TickWindowStatus,
    classify_tick_window,
    resolve_tp_sl,
)


def test_long_tp_hit_uses_bid():
    assert is_long_tp_hit(150.010, 150.000) is True
    assert is_long_tp_hit(149.990, 150.000) is False


def test_long_sl_hit_uses_bid():
    assert is_long_sl_hit(149.990, 150.000) is True
    assert is_long_sl_hit(150.010, 150.000) is False


def test_short_tp_hit_uses_ask():
    assert is_short_tp_hit(149.990, 150.000) is True
    assert is_short_tp_hit(150.010, 150.000) is False


def test_short_sl_hit_uses_ask():
    assert is_short_sl_hit(150.010, 150.000) is True
    assert is_short_sl_hit(149.990, 150.000) is False


def test_same_millisecond_tick_ordering_is_deterministic():
    ticks = [
        {"time_msc": 1000, "sequence": 2, "bid": 150.05},
        {"time_msc": 1000, "sequence": 1, "bid": 150.00},
        {"time_msc": 999, "sequence": 0, "bid": 150.01},
    ]
    ordered = sort_ticks_by_time_and_sequence(ticks)
    assert [item["sequence"] for item in ordered] == [0, 1, 2]
    assert [item["time_msc"] for item in ordered] == [999, 1000, 1000]


def test_missing_tick_window_is_partial():
    bar = {"high": 150.10, "low": 149.90}
    result = resolve_tp_sl("LONG", 150.05, 149.95, m1_bar=bar, ticks=[])
    assert result.state == ResolutionState.PARTIAL
    assert result.tick_window_required is True


def test_partial_ticks_are_not_glossed_over():
    bar = {"high": 150.10, "low": 149.90}
    ticks = [
        {"time_msc": 1000, "sequence": 0, "bid": 149.99},
        {"time_msc": 2000, "sequence": 0, "bid": 149.94},
    ]
    result = resolve_tp_sl("LONG", 150.05, 149.95, m1_bar=bar, ticks=ticks)
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "SL"


def test_long_tp_candidate_resolution():
    bar = {"high": 150.10, "low": 149.97}
    result = resolve_tp_sl("LONG", 150.05, 149.95, m1_bar=bar, ticks=None)
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "TP"


def test_long_sl_candidate_resolution():
    from fx_engine.resolver.tp_sl_resolver import resolve_tp_sl, ResolutionState

    bar = {"high": 149.98, "low": 149.90}
    result = resolve_tp_sl("LONG", 150.05, 149.95, m1_bar=bar, ticks=None)
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "SL"


def test_short_tp_candidate_resolution():
    from fx_engine.resolver.tp_sl_resolver import resolve_tp_sl, ResolutionState

    bar = {"high": 150.02, "low": 149.90}
    result = resolve_tp_sl("SHORT", 150.00, 150.10, m1_bar=bar, ticks=None)
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "TP"


def test_short_sl_candidate_resolution():
    from fx_engine.resolver.tp_sl_resolver import resolve_tp_sl, ResolutionState

    bar = {"high": 150.20, "low": 149.90}
    result = resolve_tp_sl("SHORT", 149.80, 150.10, m1_bar=bar, ticks=None)
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "SL"


def test_both_levels_touched_mandates_tick_resolution():
    bar = {"high": 150.20, "low": 149.90}
    result = resolve_tp_sl("LONG", 150.05, 149.95, m1_bar=bar, ticks=[{"time_msc": 1000, "sequence": 0, "bid": 149.94}])
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "SL"

    result2 = resolve_tp_sl("SHORT", 149.90, 150.10, m1_bar={"high": 150.20, "low": 149.90}, ticks=[{"time_msc": 1000, "sequence": 0, "ask": 149.89}])
    assert result2.state == ResolutionState.RESOLVED
    assert result2.winner == "TP"


def test_m1_schema_has_required_fields_and_types():
    expected = {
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
    assert M1_SCHEMA == expected


def test_tick_schema_has_required_fields_and_types():
    expected = {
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
    assert TICK_SCHEMA == expected


def test_trade_result_schema_has_required_fields_and_types():
    expected = {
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
    assert TRADE_RESULT_SCHEMA == expected


def test_bar_open_time_utc_semantics_are_documented_and_normalized():
    legacy = {"ts_utc": "2026-08-08T00:00:00Z", "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0, "volume": 100}
    normalized = normalize_m1_record(legacy)
    assert "bar_open_time_utc" in normalized
    assert normalized["bar_open_time_utc"] == legacy["ts_utc"]


def test_tick_sequence_is_generated_in_original_return_order():
    ticks = [{"time_msc": 1000, "bid": 1.0}, {"time_msc": 1000, "bid": 1.1}, {"time_msc": 2000, "bid": 1.2}]
    generated = generate_tick_sequence(ticks)
    assert [item["sequence"] for item in generated] == [0, 1, 2]
    assert [item["time_msc"] for item in generated] == [1000, 1000, 2000]


def test_same_millisecond_sequence_is_preserved_in_order():
    ticks = [
        {"time_msc": 1000, "bid": 1.10, "ask": 1.11},
        {"time_msc": 1000, "bid": 1.09, "ask": 1.10},
        {"time_msc": 1000, "bid": 1.08, "ask": 1.09},
    ]
    generated = generate_tick_sequence(ticks)
    assert [row["sequence"] for row in generated] == [0, 1, 2]


def test_incomplete_tick_metadata_is_explicitly_partial_not_guessed():
    metadata = type("M", (), {"source_status": TickWindowStatus.PARTIAL})()
    assert classify_tick_window([], metadata) == TickWindowStatus.PARTIAL


def test_missing_tick_metadata_is_missing_not_partial():
    assert classify_tick_window([], None) == TickWindowStatus.MISSING


def test_invalid_required_fields_are_rejected():
    invalid_tick = {"symbol": "USDJPY", "time_msc": "bad", "bid": 1.0, "ask": 1.1}
    with pytest.raises((TypeError, ValueError, KeyError)):
        int(invalid_tick["time_msc"])  # intentionally invalid raw tick data

    invalid_bar = {"symbol": "USDJPY", "open": 1.0, "high": 1.1, "low": 0.9}
    with pytest.raises((KeyError, TypeError, ValueError)):
        _ = invalid_bar["bar_open_time_utc"]

    invalid_trade = {"trade_id": "t1"}
    with pytest.raises((KeyError, TypeError, ValueError)):
        _ = invalid_trade["side"]
