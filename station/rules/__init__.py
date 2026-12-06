"""Actuator rules: walk-conditions verdict -> LED and buzzer (#22), and the game feedback (#35).

The daemon (#17) only needs ``rules.hook.ConditionsRules``; see that module and
docs/actuator-rules.md for the pending dependencies (``DEPENDENCY(#N)`` markers).
"""

from .engine import DEFAULT_RULES_CONFIG, Rule, RuleEngine, Timing, Trigger, rules_from_config
from .feedback import PATTERNS, GameFeedback, Pattern
from .outputs import LED_MODES, SOUNDS, Actuators, GpioActuators, RecordingActuators

__all__ = [
    "DEFAULT_RULES_CONFIG",
    "LED_MODES",
    "PATTERNS",
    "SOUNDS",
    "Actuators",
    "GameFeedback",
    "GpioActuators",
    "Pattern",
    "RecordingActuators",
    "Rule",
    "RuleEngine",
    "Timing",
    "Trigger",
    "rules_from_config",
]
