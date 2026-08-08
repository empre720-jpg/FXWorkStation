"""TP/SL resolution logic for M1 candidate filtering and tick exact resolution."""

from .tp_sl_resolver import (
    M1CandidateResult,
    ResolutionState,
    resolve_tp_sl,
)

__all__ = ["M1CandidateResult", "ResolutionState", "resolve_tp_sl"]
