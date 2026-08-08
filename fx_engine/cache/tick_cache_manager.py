"""Tick cache manager with explicit range checks and fetch metadata."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Iterable

import pandas as pd

from fx_engine.execution.execution_logic import generate_tick_sequence, sort_ticks_by_time_and_sequence
from fx_engine.metadata.fetch_metadata import CoverageStatus, FetchMetadata
from fx_engine.storage.parquet_store import ParquetStore


class TickCacheManager:
    """Load cached ticks, fetch missing range, and merge without destroying original order."""

    def __init__(self, store: ParquetStore, symbol: str):
        self.store = store
        self.symbol = symbol

    @staticmethod
    def _normalize_datetime(value: dt.datetime) -> dt.datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=dt.timezone.utc)
        return value.astimezone(dt.timezone.utc)

    def _chunk_path(self, start: dt.datetime, end: dt.datetime) -> Path:
        start_u = self._normalize_datetime(start)
        end_u = self._normalize_datetime(end)
        safe_start = start_u.strftime("%Y%m%dT%H%M%SZ")
        safe_end = end_u.strftime("%Y%m%dT%H%M%SZ")
        return self.store.root / "ticks" / self.symbol / start_u.strftime("%Y") / start_u.strftime("%m") / f"part-{safe_start}-{safe_end}.parquet"

    def _coverage_manifest_path(self) -> Path:
        return self.store.root / "coverage_manifest.json"

    def _load_coverage_manifest(self) -> list[dict]:
        path = self._coverage_manifest_path()
        if not path.exists():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            return payload.get("records", [])
        return []

    def _save_coverage_manifest(self, records: list[dict]) -> None:
        path = self._coverage_manifest_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(records, indent=2, default=str), encoding="utf-8")

    def _append_coverage_record(self, metadata: FetchMetadata) -> None:
        records = self._load_coverage_manifest()
        payload = metadata.to_dict()
        key = (
            payload.get("symbol"),
            payload.get("data_type"),
            payload.get("requested_start_utc"),
            payload.get("requested_end_utc"),
        )
        filtered = [item for item in records if (
            item.get("symbol"),
            item.get("data_type"),
            item.get("requested_start_utc"),
            item.get("requested_end_utc"),
        ) != key]
        filtered.append(payload)
        self._save_coverage_manifest(filtered)

    def _intervals_for_symbol(self) -> list[tuple[dt.datetime, dt.datetime, dict]]:
        intervals = []
        for record in self._load_coverage_manifest():
            if record.get("symbol") != self.symbol:
                continue
            start_raw = record.get("requested_start_utc")
            end_raw = record.get("requested_end_utc")
            if start_raw is None or end_raw is None:
                continue
            if record.get("coverage_status") not in {CoverageStatus.COMPLETE, CoverageStatus.PARTIAL}:
                continue
            if not record.get("fetch_success", False):
                continue
            start_dt = dt.datetime.fromisoformat(start_raw)
            end_dt = dt.datetime.fromisoformat(end_raw)
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=dt.timezone.utc)
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=dt.timezone.utc)
            intervals.append((start_dt.astimezone(dt.timezone.utc), end_dt.astimezone(dt.timezone.utc), record))
        return sorted(intervals, key=lambda value: value[0])

    def _missing_ranges(self, start: dt.datetime, end: dt.datetime) -> list[tuple[dt.datetime, dt.datetime]]:
        start_u = self._normalize_datetime(start)
        end_u = self._normalize_datetime(end)
        covered = self._intervals_for_symbol()
        if not covered:
            return [(start_u, end_u)]

        missing = []
        cursor = start_u
        for interval_start, interval_end, _record in covered:
            if interval_end <= cursor:
                continue
            if interval_start > cursor:
                missing.append((cursor, min(interval_start, end_u)))
            cursor = max(cursor, interval_end)
            if cursor >= end_u:
                break
        if cursor < end_u:
            missing.append((cursor, end_u))
        return missing

    def _interval_covered(self, start: dt.datetime, end: dt.datetime) -> bool:
        return not self._missing_ranges(start, end)

    def _build_metadata(self, start: dt.datetime, end: dt.datetime, rows: list[dict], *, fetch_success: bool, coverage_status: str, cache_file: str | None = None, mt5_error_code: int | None = None, mt5_error_message: str | None = None) -> FetchMetadata:
        start_u = self._normalize_datetime(start)
        end_u = self._normalize_datetime(end)
        metadata = FetchMetadata(
            symbol=self.symbol,
            data_type="TICK",
            requested_start_utc=start_u,
            requested_end_utc=end_u,
            actual_first_time_utc=None,
            actual_last_time_utc=None,
            returned_row_count=len(rows),
            fetch_success=fetch_success,
            mt5_error_code=mt5_error_code,
            mt5_error_message=mt5_error_message,
            fetched_at_utc=dt.datetime.now(dt.timezone.utc),
            cache_file=cache_file,
            coverage_status=coverage_status,
        )
        if rows:
            ordered = sort_ticks_by_time_and_sequence(rows)
            min_time = min(int(t["time_msc"]) for t in ordered)
            max_time = max(int(t["time_msc"]) for t in ordered)
            metadata.actual_first_time_utc = pd.to_datetime(min_time, unit="ms", utc=True).to_pydatetime()
            metadata.actual_last_time_utc = pd.to_datetime(max_time, unit="ms", utc=True).to_pydatetime()
        return metadata

    def read_cached_chunk(self, start: dt.datetime, end: dt.datetime) -> list[dict]:
        path = self._chunk_path(start, end)
        if not path.exists():
            return []
        df = pd.read_parquet(path)
        rows = df.to_dict(orient="records")
        return rows

    def write_cached_chunk(self, ticks: Iterable[dict], start: dt.datetime, end: dt.datetime) -> Path:
        rows = list(ticks)
        path = self._chunk_path(start, end)
        path.parent.mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame(rows)
        temp_path = path.with_suffix(".tmp")
        df.to_parquet(temp_path, index=False)
        temp_path.replace(path)
        self._append_coverage_record(
            self._build_metadata(
                start,
                end,
                rows,
                fetch_success=True,
                coverage_status=CoverageStatus.COMPLETE,
                cache_file=str(path),
            )
        )
        return path

    def request_ticks(self, start: dt.datetime, end: dt.datetime, fetcher=None) -> tuple[list[dict], FetchMetadata]:
        start_u = self._normalize_datetime(start)
        end_u = self._normalize_datetime(end)

        exact_file = self._chunk_path(start_u, end_u)
        exact_rows = self.read_cached_chunk(start_u, end_u)
        exact_manifest = [
            (interval_start, interval_end, record)
            for interval_start, interval_end, record in self._intervals_for_symbol()
            if interval_start == start_u and interval_end == end_u and record.get("fetch_success")
        ]

        if exact_manifest and exact_manifest[0][2].get("coverage_status") == CoverageStatus.COMPLETE:
            ordered = sort_ticks_by_time_and_sequence(exact_rows)
            metadata = self._build_metadata(start_u, end_u, ordered, fetch_success=True, coverage_status=CoverageStatus.COMPLETE, cache_file=str(exact_file))
            return ordered, metadata

        if exact_rows and not exact_manifest:
            ordered = sort_ticks_by_time_and_sequence(exact_rows)
            metadata = self._build_metadata(start_u, end_u, ordered, fetch_success=True, coverage_status=CoverageStatus.PARTIAL, cache_file=str(exact_file))
            return ordered, metadata

        complete_intervals = [
            (interval_start, interval_end, record)
            for interval_start, interval_end, record in self._intervals_for_symbol()
            if interval_start <= start_u and interval_end >= end_u and record.get("coverage_status") == CoverageStatus.COMPLETE and record.get("fetch_success")
        ]
        if complete_intervals:
            cached_rows = []
            for _, _, record in complete_intervals:
                cache_file = record.get("cache_file")
                if cache_file and Path(cache_file).exists():
                    cached_rows.extend(pd.read_parquet(cache_file).to_dict(orient="records"))
            ordered = sort_ticks_by_time_and_sequence(cached_rows)
            metadata = self._build_metadata(start_u, end_u, ordered, fetch_success=True, coverage_status=CoverageStatus.COMPLETE, cache_file=str(Path(complete_intervals[0][2].get("cache_file", exact_file))))
            return ordered, metadata

        cached_rows = []
        for interval_start, interval_end, record in self._intervals_for_symbol():
            if not (interval_start < end_u and interval_end > start_u):
                continue
            cache_file = record.get("cache_file")
            if cache_file and Path(cache_file).exists():
                cached_rows.extend(pd.read_parquet(cache_file).to_dict(orient="records"))

        missing_ranges = self._missing_ranges(start_u, end_u)
        if fetcher is None:
            ordered = sort_ticks_by_time_and_sequence(cached_rows)
            metadata = self._build_metadata(start_u, end_u, ordered, fetch_success=bool(ordered), coverage_status=CoverageStatus.COMPLETE if not missing_ranges else CoverageStatus.PARTIAL if ordered else CoverageStatus.MISSING)
            return ordered, metadata

        merged_rows = sort_ticks_by_time_and_sequence(cached_rows)
        for range_start, range_end in missing_ranges:
            try:
                fetched = fetcher(range_start, range_end)
            except Exception as exc:
                fetched = []
                metadata = self._build_metadata(start_u, end_u, merged_rows, fetch_success=False, coverage_status=CoverageStatus.ERROR, mt5_error_message=str(exc))
                self._append_coverage_record(metadata)
                return merged_rows, metadata

            if fetched is None:
                fetched = []

            normalized = generate_tick_sequence(fetched) if fetched else []
            ordered = sort_ticks_by_time_and_sequence(normalized)
            if fetched:
                path = self.write_cached_chunk(ordered, range_start, range_end)
                merged_rows.extend(ordered)
            else:
                self._append_coverage_record(self._build_metadata(range_start, range_end, [], fetch_success=True, coverage_status=CoverageStatus.COMPLETE, cache_file=None, mt5_error_code=None, mt5_error_message="No ticks returned; interval query succeeded"))

        merged_rows = sort_ticks_by_time_and_sequence(merged_rows)
        coverage_status = CoverageStatus.COMPLETE if not self._missing_ranges(start_u, end_u) else CoverageStatus.PARTIAL if merged_rows else CoverageStatus.MISSING
        metadata = self._build_metadata(start_u, end_u, merged_rows, fetch_success=True, coverage_status=coverage_status)
        return merged_rows, metadata
