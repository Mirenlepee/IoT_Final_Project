"""Nature Guess game logic (pure Python, no I/O). See ``docs/game-design.md``."""

from .logic import (
    DEFAULT_CONFIG,
    Difficulty,
    GameConfig,
    GameSession,
    InvalidGuessError,
    Quantity,
    Question,
    RoundResult,
    Tolerance,
    base_score,
    max_session_total,
    round_half_up,
    streak_multiplier,
    tolerance,
    validate_guess,
)

__all__ = [
    "DEFAULT_CONFIG",
    "Difficulty",
    "GameConfig",
    "GameSession",
    "InvalidGuessError",
    "Quantity",
    "Question",
    "RoundResult",
    "Tolerance",
    "base_score",
    "max_session_total",
    "round_half_up",
    "streak_multiplier",
    "tolerance",
    "validate_guess",
]
