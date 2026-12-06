"""Game feedback on the station: the LED and the buzzer react to the player's round (#35).

After every guess the API publishes ``.../cmd/feedback {"result": ...}`` (docs/architecture.md).
The daemon passes it to ``GameFeedback.handle()``, which shows a pattern for a few seconds
and then lets the walk-conditions rules (#22) show their state again:

    result       LED (red, D5)    buzzer (D18)
    whisperer    blinks fast      three short beeps
    hit          steady           one beep
    miss         blinks slowly    silent
    void, idle   nothing / back to the conditions

The station has only one red LED (docs/hardware.md), so the patterns differ in how the LED
moves and in the sound, not in colour. While a pattern is shown the conditions are ignored
(``RuleEngine.override``): the game has priority, as ``docs/actuator-rules.md`` asks.

Nothing here blocks: the actuators blink and beep in background threads, and the return
to the conditions is a ``threading.Timer``. The LCD of the issue is not part of the station
(docs/hardware.md): ``cmd/display`` stays reserved in the MQTT contract.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass

from .engine import RuleEngine

log = logging.getLogger("station.rules.feedback")

HOLD_SECONDS = 3.0


@dataclass(frozen=True)
class Pattern:
    led: str
    sound: str | None = None


# Names of outputs.LED_MODES and outputs.SOUNDS.
PATTERNS: dict[str, Pattern] = {
    "whisperer": Pattern(led="blink_fast", sound="beep_thrice"),
    "hit": Pattern(led="on", sound="beep_once"),
    "miss": Pattern(led="blink_slow"),
}
# A void round has nothing to celebrate or regret: the player gets no points and the LED
# keeps showing the conditions.
NO_PATTERN = ("void",)


class GameFeedback:
    """Shows one pattern per round result, then returns to the conditions."""

    def __init__(
        self,
        engine: RuleEngine,
        hold_s: float = HOLD_SECONDS,
        timer_factory: Callable[..., threading.Timer] = threading.Timer,
    ) -> None:
        if hold_s <= 0:
            raise ValueError("hold_s must be positive")
        self.engine = engine
        self.hold_s = hold_s
        self._timer_factory = timer_factory
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        # A timer that is already running its callback cannot be cancelled; the generation
        # lets it see that a newer pattern replaced it.
        self._generation = 0

    def handle(self, result: str) -> bool:
        """Show the pattern of ``result``. True if a pattern was shown."""
        if result == "idle":
            self._end(None)
            return False
        if result in NO_PATTERN:
            log.debug("game feedback %r: nothing to show", result)
            return False
        pattern = PATTERNS.get(result)
        if pattern is None:
            log.warning("unknown game feedback %r", result)
            return False

        with self._lock:
            self._cancel_timer()
            self._generation += 1
            self.engine.override(pattern.led, pattern.sound)
            self._timer = self._timer_factory(self.hold_s, self._end, args=(self._generation,))
            self._timer.daemon = True  # never keeps the station from stopping
            self._timer.start()
        log.info("game feedback %s: LED %s, sound %s", result, pattern.led, pattern.sound or "-")
        return True

    def close(self) -> None:
        """Cancel the pending return to the conditions (the actuators are closed by the caller)."""
        with self._lock:
            self._cancel_timer()
            self._generation += 1

    def _end(self, generation: int | None) -> None:
        with self._lock:
            if generation is not None and generation != self._generation:
                return  # a newer pattern is being shown
            self._cancel_timer()
            self.engine.release()

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
