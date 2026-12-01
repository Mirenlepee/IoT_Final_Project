"""Walk conditions verdict (pure Python, no I/O). See ``docs/conditions.md``."""

from .classify import (
    AIR_QUALITY_LEVELS,
    THRESHOLDS,
    Bands,
    Level,
    Reason,
    Verdict,
    classify,
    grafana_thresholds,
)

__all__ = [
    "AIR_QUALITY_LEVELS",
    "THRESHOLDS",
    "Bands",
    "Level",
    "Reason",
    "Verdict",
    "classify",
    "grafana_thresholds",
]
