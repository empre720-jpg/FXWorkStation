"""Bid/Ask-aware execution logic for TP/SL checks and tick ordering."""

from __future__ import annotations

from typing import Iterable, List, Sequence


def generate_tick_sequence(ticks: Sequence[dict]) -> List[dict]:
    """Generate sequence in original MT5 return order for ticks sharing the same time_msc."""
    generated = []
    for idx, tick in enumerate(ticks):
        rec = dict(tick)
        rec["sequence"] = int(idx)
        generated.append(rec)
    return generated


def is_long_tp_hit(bid: float, tp: float) -> bool:
    """True when LONG TP is hit on the executable Bid side."""
    return bid >= tp


def is_long_sl_hit(bid: float, sl: float) -> bool:
    """True when LONG SL is hit on the executable Bid side."""
    return bid <= sl


def is_short_tp_hit(ask: float, tp: float) -> bool:
    """True when SHORT TP is hit on the executable Ask side."""
    return ask <= tp


def is_short_sl_hit(ask: float, sl: float) -> bool:
    """True when SHORT SL is hit on the executable Ask side."""
    return ask >= sl


def sort_ticks_by_time_and_sequence(ticks: Sequence[dict]) -> List[dict]:
    """Sort ticks by time_msc and sequence for deterministic first-hit ordering."""
    return sorted(
        ticks,
        key=lambda tick: (
            int(tick.get("time_msc", 0)),
            int(tick.get("sequence", 0)),
        ),
    )


def tick_first_hit_for_long(ticks: Iterable[dict], tp: float, sl: float) -> str | None:
    """Return the first executable hit for a LONG trade across tick data."""
    ordered = sort_ticks_by_time_and_sequence(list(ticks))
    for tick in ordered:
        bid = float(tick.get("bid", float("nan")))
        if is_long_tp_hit(bid, tp):
            return "TP"
        if is_long_sl_hit(bid, sl):
            return "SL"
    return None


def tick_first_hit_for_short(ticks: Iterable[dict], tp: float, sl: float) -> str | None:
    """Return the first executable hit for a SHORT trade across tick data."""
    ordered = sort_ticks_by_time_and_sequence(list(ticks))
    for tick in ordered:
        ask = float(tick.get("ask", float("nan")))
        if is_short_tp_hit(ask, tp):
            return "TP"
        if is_short_sl_hit(ask, sl):
            return "SL"
    return None
