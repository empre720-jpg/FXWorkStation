"""Integration point between M1 candidate detection and tick cache resolution."""

from __future__ import annotations

from typing import Iterable, Optional

from fx_engine.cache.tick_cache_manager import TickCacheManager
from fx_engine.resolver.tp_sl_resolver import M1CandidateResult, ResolutionState, resolve_tp_sl


def resolve_with_cache(
    side: str,
    tp: float,
    sl: float,
    m1_bar: Optional[dict],
    tick_cache_manager: Optional[TickCacheManager],
    start_utc,
    end_utc,
    fetcher=None,
) -> M1CandidateResult:
    """Resolve a candidate using M1 first, and fetch cached or missing ticks only when required."""
    if m1_bar is None:
        return M1CandidateResult(
            state=ResolutionState.UNRESOLVED,
            reason="missing_m1_bar",
            tick_window_required=False,
        )

    candidate = resolve_tp_sl(side, tp, sl, m1_bar=m1_bar, ticks=None)
    if candidate.state == ResolutionState.RESOLVED:
        return candidate

    if tick_cache_manager is None:
        return M1CandidateResult(
            state=ResolutionState.PARTIAL,
            reason="missing_cache_manager",
            tick_window_required=True,
            candidate_bar=m1_bar,
        )

    ticks, metadata = tick_cache_manager.request_ticks(start_utc, end_utc, fetcher=fetcher)
    return resolve_tp_sl(side, tp, sl, m1_bar=m1_bar, ticks=ticks)
