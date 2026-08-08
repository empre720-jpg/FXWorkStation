"""Resolver for M1 candidate filtering and exact tick-level TP/SL resolution."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable, List, Optional

from fx_engine.execution.execution_logic import (
    tick_first_hit_for_long,
    tick_first_hit_for_short,
)


class ResolutionState(str, Enum):
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"
    PARTIAL = "PARTIAL"


class TickWindowStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    MISSING = "MISSING"


@dataclass
class TickWindowMetadata:
    expected_start_utc: Optional[int] = None
    expected_end_utc: Optional[int] = None
    actual_start_utc: Optional[int] = None
    actual_end_utc: Optional[int] = None
    rows: int = 0
    source_status: TickWindowStatus = TickWindowStatus.MISSING


@dataclass
class M1CandidateResult:
    state: ResolutionState
    reason: str
    touched_tp: bool = False
    touched_sl: bool = False
    winner: Optional[str] = None
    tick_window_required: bool = False
    candidate_bar: Optional[dict] = None
    tick_window_status: TickWindowStatus = TickWindowStatus.MISSING


def classify_tick_window(
    ticks: Optional[Iterable[dict]] = None,
    metadata: Optional[TickWindowMetadata] = None,
    *,
    expected_start_utc: Optional[int] = None,
    expected_end_utc: Optional[int] = None,
) -> TickWindowStatus:
    """Classify tick-window completeness using explicit fetch metadata.

    Raw tick arrays alone cannot prove completeness. A tick window is only COMPLETE when the
    fetch metadata confirms the requested range was fully covered; PARTIAL when it is known
    to be incomplete; MISSING when no covering data exists.
    """
    if metadata is not None:
        if metadata.source_status == TickWindowStatus.COMPLETE:
            return TickWindowStatus.COMPLETE
        if metadata.source_status == TickWindowStatus.PARTIAL:
            return TickWindowStatus.PARTIAL
        if metadata.source_status == TickWindowStatus.MISSING:
            return TickWindowStatus.MISSING

    if ticks is None:
        return TickWindowStatus.MISSING

    tick_list = list(ticks)
    if not tick_list:
        return TickWindowStatus.MISSING

    if expected_start_utc is not None and expected_end_utc is not None:
        first = min(int(tick.get("time_msc", 0)) for tick in tick_list)
        last = max(int(tick.get("time_msc", 0)) for tick in tick_list)
        if first <= expected_start_utc and last >= expected_end_utc:
            return TickWindowStatus.COMPLETE
        return TickWindowStatus.PARTIAL

    return TickWindowStatus.COMPLETE


def detect_m1_candidate(bar: dict, side: str, tp: float, sl: float) -> M1CandidateResult:
    """Check whether the bar is a candidate and whether the M1 signal alone is enough."""
    if not bar:
        return M1CandidateResult(
            state=ResolutionState.UNRESOLVED,
            reason="empty_bar",
            tick_window_required=False,
        )

    high = float(bar.get("high", float("nan")))
    low = float(bar.get("low", float("nan")))

    if side == "LONG":
        tp_touched = high >= tp
        sl_touched = low <= sl
        if tp_touched and not sl_touched:
            return M1CandidateResult(
                state=ResolutionState.RESOLVED,
                reason="tp_only_touch",
                touched_tp=True,
                touched_sl=False,
                winner="TP",
                tick_window_required=False,
                candidate_bar=bar,
            )
        if sl_touched and not tp_touched:
            return M1CandidateResult(
                state=ResolutionState.RESOLVED,
                reason="sl_only_touch",
                touched_tp=False,
                touched_sl=True,
                winner="SL",
                tick_window_required=False,
                candidate_bar=bar,
            )
        if tp_touched and sl_touched:
            return M1CandidateResult(
                state=ResolutionState.UNRESOLVED,
                reason="both_levels_touched_same_bar",
                touched_tp=True,
                touched_sl=True,
                winner=None,
                tick_window_required=True,
                candidate_bar=bar,
            )
        return M1CandidateResult(
            state=ResolutionState.RESOLVED,
            reason="no_touch",
            touched_tp=False,
            touched_sl=False,
            winner=None,
            tick_window_required=False,
            candidate_bar=bar,
        )

    if side == "SHORT":
        tp_touched = low <= tp
        sl_touched = high >= sl
        if tp_touched and not sl_touched:
            return M1CandidateResult(
                state=ResolutionState.RESOLVED,
                reason="tp_only_touch",
                touched_tp=True,
                touched_sl=False,
                winner="TP",
                tick_window_required=False,
                candidate_bar=bar,
            )
        if sl_touched and not tp_touched:
            return M1CandidateResult(
                state=ResolutionState.RESOLVED,
                reason="sl_only_touch",
                touched_tp=False,
                touched_sl=True,
                winner="SL",
                tick_window_required=False,
                candidate_bar=bar,
            )
        if tp_touched and sl_touched:
            return M1CandidateResult(
                state=ResolutionState.UNRESOLVED,
                reason="both_levels_touched_same_bar",
                touched_tp=True,
                touched_sl=True,
                winner=None,
                tick_window_required=True,
                candidate_bar=bar,
            )
        return M1CandidateResult(
            state=ResolutionState.RESOLVED,
            reason="no_touch",
            touched_tp=False,
            touched_sl=False,
            winner=None,
            tick_window_required=False,
            candidate_bar=bar,
        )

    return M1CandidateResult(
        state=ResolutionState.UNRESOLVED,
        reason="unknown_side",
        tick_window_required=False,
        candidate_bar=bar,
    )


def resolve_tp_sl(
    side: str,
    tp: float,
    sl: float,
    m1_bar: Optional[dict] = None,
    ticks: Optional[Iterable[dict]] = None,
) -> M1CandidateResult:
    """Resolve TP/SL from M1 candidate logic and exact tick-level check if needed."""
    if m1_bar is None:
        return M1CandidateResult(
            state=ResolutionState.UNRESOLVED,
            reason="missing_m1_bar",
            tick_window_required=False,
        )

    candidate = detect_m1_candidate(m1_bar, side, tp, sl)
    if candidate.state == ResolutionState.RESOLVED:
        return candidate

    if candidate.state == ResolutionState.UNRESOLVED and not candidate.tick_window_required:
        return candidate

    if ticks is None:
        return M1CandidateResult(
            state=ResolutionState.PARTIAL,
            reason="ambiguous_bar_missing_ticks",
            touched_tp=candidate.touched_tp,
            touched_sl=candidate.touched_sl,
            winner=None,
            tick_window_required=True,
            candidate_bar=m1_bar,
        )

    tick_list = list(ticks)
    if not tick_list:
        return M1CandidateResult(
            state=ResolutionState.PARTIAL,
            reason="ambiguous_bar_empty_tick_window",
            touched_tp=candidate.touched_tp,
            touched_sl=candidate.touched_sl,
            winner=None,
            tick_window_required=True,
            candidate_bar=m1_bar,
        )

    if side == "LONG":
        winner = tick_first_hit_for_long(tick_list, tp, sl)
    elif side == "SHORT":
        winner = tick_first_hit_for_short(tick_list, tp, sl)
    else:
        return M1CandidateResult(
            state=ResolutionState.UNRESOLVED,
            reason="unknown_side",
            tick_window_required=False,
            candidate_bar=m1_bar,
        )

    if winner is None:
        return M1CandidateResult(
            state=ResolutionState.PARTIAL,
            reason="tick_window_did_not_show_hit",
            touched_tp=candidate.touched_tp,
            touched_sl=candidate.touched_sl,
            winner=None,
            tick_window_required=True,
            candidate_bar=m1_bar,
        )

    return M1CandidateResult(
        state=ResolutionState.RESOLVED,
        reason="tick_resolved",
        touched_tp=candidate.touched_tp,
        touched_sl=candidate.touched_sl,
        winner=winner,
        tick_window_required=True,
        candidate_bar=m1_bar,
    )
