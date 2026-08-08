import datetime as dt
from pathlib import Path

import pandas as pd

from fx_engine.cache.tick_cache_manager import TickCacheManager
from fx_engine.execution.execution_logic import generate_tick_sequence
from fx_engine.metadata.fetch_metadata import CoverageStatus
from fx_engine.resolver.tp_sl_resolver import ResolutionState, classify_tick_window, resolve_tp_sl
from fx_engine.schemas.m1_schema import M1_SCHEMA, normalize_m1_record
from fx_engine.schemas.tick_schema import TICK_SCHEMA
from fx_engine.storage.parquet_store import ParquetStore


def test_m1_normalization_uses_bar_open_time_utc():
    raw = {"time": 1700000000, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0, "tick_volume": 100}
    normalized = normalize_m1_record({
        "symbol": "USDJPY",
        "timeframe": "M1",
        "ts_utc": pd.to_datetime(raw["time"], unit="s", utc=True),
        "open": raw["open"],
        "high": raw["high"],
        "low": raw["low"],
        "close": raw["close"],
        "volume": raw["tick_volume"],
        "source": "MT5",
        "quality_flag": "ok",
    })
    assert "bar_open_time_utc" in normalized
    assert normalized["bar_open_time_utc"] == pd.to_datetime(raw["time"], unit="s", utc=True)


def test_tick_sequence_generation_preserves_original_order():
    ticks = [
        {"time_msc": 1000, "bid": 1.0, "ask": 1.01, "last": 1.0, "volume": 2},
        {"time_msc": 1000, "bid": 1.02, "ask": 1.03, "last": 1.02, "volume": 3},
        {"time_msc": 2000, "bid": 1.04, "ask": 1.05, "last": 1.04, "volume": 1},
    ]
    generated = generate_tick_sequence(ticks)
    assert [r["sequence"] for r in generated] == [0, 1, 2]
    assert [r["time_msc"] for r in generated] == [1000, 1000, 2000]


def test_time_msc_remains_milliseconds_and_round_trips_through_parquet(tmp_path):
    source = [
        {"symbol": "USDJPY", "ts_utc": pd.to_datetime(1785974400023, unit="ms", utc=True), "time_msc": 1785974400023, "sequence": 0, "bid": 157.723, "ask": 157.773, "last": 0.0, "volume": 0, "source": "MT5", "quality_flag": "ok"},
        {"symbol": "USDJPY", "ts_utc": pd.to_datetime(1785974401023, unit="ms", utc=True), "time_msc": 1785974401023, "sequence": 1, "bid": 157.724, "ask": 157.774, "last": 0.0, "volume": 0, "source": "MT5", "quality_flag": "ok"},
    ]
    path = Path(tmp_path) / "ticks" / "USDJPY.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(source).to_parquet(path, index=False)
    result = pd.read_parquet(path)
    assert result["time_msc"].dtype.kind in {"i", "u"}
    assert result["time_msc"].tolist() == [1785974400023, 1785974401023]
    assert pd.to_datetime(result["time_msc"], unit="ms", utc=True).tolist() == [pd.to_datetime(1785974400023, unit="ms", utc=True), pd.to_datetime(1785974401023, unit="ms", utc=True)]


def test_cache_hit_uses_local_parquet(tmp_path):
    store = ParquetStore(tmp_path)
    manager = TickCacheManager(store, "USDJPY")
    start = dt.datetime(2026, 8, 7, 0, 0, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 8, 7, 0, 1, tzinfo=dt.timezone.utc)
    rows = [
        {"symbol": "USDJPY", "time_msc": 1750000000000, "sequence": 0, "bid": 150.0, "ask": 150.1, "last": 150.05, "volume": 1, "source": "MT5", "quality_flag": "ok"},
        {"symbol": "USDJPY", "time_msc": 1750000001000, "sequence": 1, "bid": 149.95, "ask": 150.05, "last": 149.97, "volume": 2, "source": "MT5", "quality_flag": "ok"},
    ]
    manager.write_cached_chunk(rows, start, end)
    cached, metadata = manager.request_ticks(start, end, fetcher=None)
    assert len(cached) == 2
    assert metadata.coverage_status == CoverageStatus.COMPLETE


def test_cache_miss_returns_missing_metadata(tmp_path):
    store = ParquetStore(tmp_path)
    manager = TickCacheManager(store, "USDJPY")
    start = dt.datetime(2026, 8, 8, 0, 0, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 8, 8, 0, 1, tzinfo=dt.timezone.utc)
    cached, metadata = manager.request_ticks(start, end, fetcher=None)
    assert cached == []
    assert metadata.coverage_status == CoverageStatus.MISSING


def test_partial_interval_fetches_only_missing_range(tmp_path):
    store = ParquetStore(tmp_path)
    manager = TickCacheManager(store, "USDJPY")
    first_start = dt.datetime(2026, 8, 9, 0, 0, tzinfo=dt.timezone.utc)
    first_end = dt.datetime(2026, 8, 9, 0, 30, tzinfo=dt.timezone.utc)
    rows = [{"symbol": "USDJPY", "time_msc": 1750000000000, "sequence": 0, "bid": 150.0, "ask": 150.1, "last": 150.05, "volume": 1, "source": "MT5", "quality_flag": "ok"}]
    manager.write_cached_chunk(rows, first_start, first_end)
    manager._append_coverage_record(manager._build_metadata(first_start, first_end, rows, fetch_success=True, coverage_status=CoverageStatus.COMPLETE, cache_file=str(manager._chunk_path(first_start, first_end))))

    request_start = dt.datetime(2026, 8, 9, 0, 0, tzinfo=dt.timezone.utc)
    request_end = dt.datetime(2026, 8, 9, 1, 0, tzinfo=dt.timezone.utc)
    calls = []

    def fetcher(start_dt, end_dt):
        calls.append((start_dt, end_dt))
        if start_dt == dt.datetime(2026, 8, 9, 0, 30, tzinfo=dt.timezone.utc) and end_dt == dt.datetime(2026, 8, 9, 1, 0, tzinfo=dt.timezone.utc):
            return [{"symbol": "USDJPY", "time_msc": 1750000003000, "sequence": 0, "bid": 150.3, "ask": 150.4, "last": 150.35, "volume": 1, "source": "MT5", "quality_flag": "ok"}]
        return []

    cached, metadata = manager.request_ticks(request_start, request_end, fetcher=fetcher)
    assert calls == [(dt.datetime(2026, 8, 9, 0, 30, tzinfo=dt.timezone.utc), dt.datetime(2026, 8, 9, 1, 0, tzinfo=dt.timezone.utc))]
    assert len(cached) == 2
    assert metadata.coverage_status == CoverageStatus.COMPLETE


def test_fetch_metadata_creation_and_status_values():
    from fx_engine.metadata.fetch_metadata import FetchMetadata

    meta = FetchMetadata(
        symbol="USDJPY",
        data_type="TICK",
        requested_start_utc=dt.datetime(2026, 8, 7, tzinfo=dt.timezone.utc),
        requested_end_utc=dt.datetime(2026, 8, 7, 0, 1, tzinfo=dt.timezone.utc),
        actual_first_time_utc=dt.datetime(2026, 8, 7, tzinfo=dt.timezone.utc),
        actual_last_time_utc=dt.datetime(2026, 8, 7, 0, 1, tzinfo=dt.timezone.utc),
        returned_row_count=5,
        fetch_success=True,
        mt5_error_code=None,
        mt5_error_message=None,
        fetched_at_utc=dt.datetime.now(dt.timezone.utc),
        cache_file="cache.parquet",
        coverage_status=CoverageStatus.COMPLETE,
    )
    assert meta.coverage_status == CoverageStatus.COMPLETE
    payload = meta.to_dict()
    assert payload["coverage_status"] == CoverageStatus.COMPLETE


def test_resolver_uses_cached_ticks_when_required(tmp_path):
    bar = {"high": 150.20, "low": 149.90}
    start = dt.datetime(2026, 8, 10, 0, 0, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 8, 10, 0, 1, tzinfo=dt.timezone.utc)
    store = ParquetStore(tmp_path)
    manager = TickCacheManager(store, "USDJPY")
    manager.write_cached_chunk([
        {"symbol": "USDJPY", "time_msc": 1750000000000, "sequence": 0, "bid": 149.94, "ask": 150.04, "last": 149.97, "volume": 1, "source": "MT5", "quality_flag": "ok"}
    ], start, end)
    result = resolve_tp_sl("LONG", 150.05, 149.95, m1_bar=bar, ticks=manager.request_ticks(start, end, fetcher=None)[0])
    assert result.state == ResolutionState.RESOLVED
    assert result.winner == "SL"


def test_classify_tick_window_uses_explicit_metadata():
    assert classify_tick_window([], None) == CoverageStatus.MISSING
    metadata = type("M", (), {"source_status": CoverageStatus.PARTIAL})()
    assert classify_tick_window([], metadata) == CoverageStatus.PARTIAL


def test_m1_schema_and_tick_schema_are_declared_and_valid():
    assert "bar_open_time_utc" in M1_SCHEMA
    assert "time_msc" in TICK_SCHEMA
    assert "sequence" in TICK_SCHEMA
