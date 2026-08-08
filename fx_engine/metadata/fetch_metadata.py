"""Explicit fetch/cache metadata used by the tick cache and fetch manager."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional


class CoverageStatus:
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    MISSING = "MISSING"
    ERROR = "ERROR"


@dataclass
class FetchMetadata:
    symbol: str
    data_type: str
    requested_start_utc: Optional[datetime] = None
    requested_end_utc: Optional[datetime] = None
    actual_first_time_utc: Optional[datetime] = None
    actual_last_time_utc: Optional[datetime] = None
    returned_row_count: int = 0
    fetch_success: bool = False
    mt5_error_code: Optional[int] = None
    mt5_error_message: Optional[str] = None
    fetched_at_utc: Optional[datetime] = None
    cache_file: Optional[str] = None
    coverage_status: str = CoverageStatus.MISSING

    def to_dict(self) -> dict:
        result = asdict(self)
        result["requested_start_utc"] = self._dt_to_iso(self.requested_start_utc)
        result["requested_end_utc"] = self._dt_to_iso(self.requested_end_utc)
        result["actual_first_time_utc"] = self._dt_to_iso(self.actual_first_time_utc)
        result["actual_last_time_utc"] = self._dt_to_iso(self.actual_last_time_utc)
        result["fetched_at_utc"] = self._dt_to_iso(self.fetched_at_utc)
        return result

    @staticmethod
    def _dt_to_iso(value):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
