"""Rule engine: "if the conditions are X, then drive the actuators" (#22).

The station daemon (#17) calls ``RuleEngine.update()`` after each reading with
the walk-conditions verdict (#21). The engine picks the first rule that matches,
and when the active rule changes it sets the LED and plays the rule's sound.

Two protections keep the station calm near a threshold:

- **Hysteresis (confirmation):** a new rule becomes active only after it has
  matched several readings in a row. Getting worse is confirmed faster than
  getting better, so a real problem is shown quickly but the LED does not flap
  when a value hovers around an edge.
- **Sound cooldown:** each sound plays at most once per cooldown period, even
  if the rule is entered again.

``update()`` never sleeps and never raises because of the hardware: an actuator
error is logged and the daemon loop goes on.

The game feedback (#35) arrives from another thread (the MQTT callback) and has
priority over the conditions: ``override()`` shows it and makes ``update()`` skip
until ``release()`` puts the LED back as the active rule says.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from .outputs import LED_MODES, SOUNDS, Actuators

log = logging.getLogger("station.rules")

LEVELS = ("good", "fair", "poor", "unknown")


@dataclass(frozen=True)
class Rule:
    """One rule. It matches when ``level`` (if set) is the verdict level and
    ``reason`` (if set) is among the verdict's reason codes."""

    name: str
    level: str | None = None
    reason: str | None = None
    led: str = "off"
    on_enter: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # Fail when the configuration is loaded, not in the park.
        if self.level is None and self.reason is None:
            raise ValueError(f"rule {self.name!r}: needs a level or a reason")
        if self.level is not None and self.level not in LEVELS:
            raise ValueError(f"rule {self.name!r}: unknown level {self.level!r}")
        if self.led not in LED_MODES:
            raise ValueError(f"rule {self.name!r}: unknown LED mode {self.led!r}")
        for sound in self.on_enter:
            if sound not in SOUNDS:
                raise ValueError(f"rule {self.name!r}: unknown sound {sound!r}")

    def matches(self, level: str, reasons: Iterable[str]) -> bool:
        return (self.level is None or self.level == level) and (
            self.reason is None or self.reason in reasons
        )


# Order matters: the first matching rule wins, and a rule higher in the list is
# "more important" (switching to it is confirmed faster). See docs/conditions.md.
DEFAULT_RULES_CONFIG: list[dict] = [
    {"name": "poor", "level": "poor", "led": "on", "on_enter": ["beep_twice"]},
    {"name": "fair", "level": "fair", "led": "blink_slow"},
    {"name": "good", "level": "good", "led": "off"},
    {"name": "unknown", "level": "unknown", "led": "off"},
]


def rules_from_config(config: Iterable[Mapping]) -> tuple[Rule, ...]:
    """Build the rules from plain dicts (e.g. loaded from JSON)."""
    return tuple(
        Rule(
            name=item["name"],
            level=item.get("level"),
            reason=item.get("reason"),
            led=item.get("led", "off"),
            on_enter=tuple(item.get("on_enter", ())),
        )
        for item in config
    )


@dataclass(frozen=True)
class Timing:
    """Hysteresis and cooldown settings. With one reading every 10 s (#17),
    the defaults mean: worse after 20 s, better after 60 s, sound every 10 min."""

    confirm_worse: int = 2
    confirm_better: int = 6
    sound_cooldown_s: float = 600.0


@dataclass(frozen=True)
class Trigger:
    """A change of active rule, as logged."""

    at: float
    rule: str
    previous: str | None
    led: str
    sounds_played: tuple[str, ...]
    sounds_skipped: tuple[str, ...]


@dataclass
class RuleEngine:
    actuators: Actuators
    rules: tuple[Rule, ...] = field(default_factory=lambda: rules_from_config(DEFAULT_RULES_CONFIG))
    timing: Timing = field(default_factory=Timing)
    clock: Callable[[], float] = time.monotonic

    def __post_init__(self) -> None:
        self.active: Rule | None = None
        self._candidate: Rule | None = None
        self._candidate_count = 0
        self._last_played: dict[str, float] = {}
        self.history: list[Trigger] = []
        # The daemon loop calls update() and the MQTT thread calls override()/release().
        self._lock = threading.RLock()
        self._overridden = False

    def update(self, level: str, reasons: Iterable[str] = ()) -> Trigger | None:
        """Feed one verdict. Returns the trigger if the active rule changed.

        While the game feedback is shown (``override``) the verdict is ignored.
        """
        with self._lock:
            if self._overridden:
                return None
            return self._update(level, tuple(reasons))

    def override(self, led: str, sound: str | None = None) -> None:
        """Show ``led`` and play ``sound`` instead of the conditions, until ``release()``."""
        if led not in LED_MODES:
            raise ValueError(f"unknown LED mode: {led!r}")
        if sound is not None and sound not in SOUNDS:
            raise ValueError(f"unknown sound: {sound!r}")
        with self._lock:
            self._overridden = True
            self._safely(self.actuators.set_led, led)
            if sound is not None:
                self._safely(self.actuators.play, sound)

    def release(self) -> None:
        """End an ``override``: the LED shows again what the active rule says."""
        with self._lock:
            if not self._overridden:
                return
            self._overridden = False
            # Verdicts counted before the override are stale: start the confirmation again.
            self._candidate, self._candidate_count = None, 0
            if self.active is not None:
                self._safely(self.actuators.set_led, self.active.led)

    def _update(self, level: str, reasons: tuple[str, ...]) -> Trigger | None:
        match = next((r for r in self.rules if r.matches(level, reasons)), None)
        if match is None:
            log.debug("no rule matches level=%s reasons=%s", level, reasons)
            return None

        if self.active is None:  # first reading after start: apply at once
            return self._activate(match, level, reasons)

        if match == self.active:
            self._candidate, self._candidate_count = None, 0
            return None

        if match == self._candidate:
            self._candidate_count += 1
        else:
            self._candidate, self._candidate_count = match, 1

        worse = self.rules.index(match) < self.rules.index(self.active)
        needed = self.timing.confirm_worse if worse else self.timing.confirm_better
        if self._candidate_count < needed:
            log.debug("rule %s pending (%d/%d)", match.name, self._candidate_count, needed)
            return None
        return self._activate(match, level, reasons)

    def _activate(self, rule: Rule, level: str, reasons: tuple[str, ...]) -> Trigger:
        now = self.clock()
        previous = self.active.name if self.active else None
        self.active, self._candidate, self._candidate_count = rule, None, 0

        self._safely(self.actuators.set_led, rule.led)
        played, skipped = [], []
        for sound in rule.on_enter:
            last = self._last_played.get(sound)
            if last is not None and now - last < self.timing.sound_cooldown_s:
                skipped.append(sound)
                continue
            if self._safely(self.actuators.play, sound):
                self._last_played[sound] = now
                played.append(sound)

        trigger = Trigger(now, rule.name, previous, rule.led, tuple(played), tuple(skipped))
        self.history.append(trigger)
        log.info(
            "rule %s triggered (from %s; level=%s, reasons=%s): LED %s, sounds %s%s",
            rule.name, previous, level, ",".join(reasons) or "-", rule.led,
            ",".join(played) or "-", f" (cooldown: {','.join(skipped)})" if skipped else "",
        )
        return trigger

    @staticmethod
    def _safely(action: Callable[[str], None], argument: str) -> bool:
        """Run an actuator call; log and swallow hardware errors."""
        try:
            action(argument)
            return True
        except Exception:  # noqa: BLE001 - a broken LED must not stop the daemon
            log.exception("actuator call %s(%s) failed", getattr(action, "__name__", action), argument)
            return False
