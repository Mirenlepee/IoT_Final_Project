"""Integration point between the station daemon and the actuator rules (#22).

This is the ONLY thing the daemon needs to call:

    from rules.hook import ConditionsRules

    conditions_rules = ConditionsRules.for_station(simulated=args.simulated)
    ...
    # in the sampling loop, after building each reading (docs/schemas):
    conditions_rules.on_reading(reading)

``on_reading`` classifies the reading with the walk-conditions verdict (#21)
and feeds the rule engine, which drives the LED and the buzzer. It never
blocks and never raises because of the hardware.

Pending dependencies (search the code for ``DEPENDENCY(#``; full table in
docs/actuator-rules.md):

- #17 sensor daemon: does not exist yet. It must create one ``ConditionsRules``
  at start-up and call ``on_reading`` after every reading.
- #14 sensor abstraction: real readings will come from it. Until then the demo
  (station/scripts/rules_demo.py) feeds scripted readings.
- #10 LED and buzzer drivers: ``GpioActuators`` creates its own gpiozero
  devices; it should delegate to the #10 drivers when they exist.
- #35 game feedback: while a round is revealed, the game should take the LED
  and buzzer. The engine has no pause yet.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Mapping
from pathlib import Path

from .engine import RuleEngine, Trigger
from .outputs import Actuators, GpioActuators, RecordingActuators

log = logging.getLogger("station.rules")


def _import_classify():
    """Import ``classify`` from the backend's ``conditions`` package (#21).

    DEPENDENCY(#17, #40): the backend is not installed as a package in the
    station's venv yet, so when the import fails we add ``backend/`` of this
    repository to ``sys.path``. Once the daemon is deployed (#40), install the
    backend in the venv (``pip install -e backend``) and delete this fallback.
    """
    try:
        from conditions import classify
    except ImportError:
        backend = Path(__file__).resolve().parents[2] / "backend"
        sys.path.insert(0, str(backend))
        from conditions import classify
    return classify


class ConditionsRules:
    """Reading → walk-conditions verdict → rule engine → LED and buzzer."""

    def __init__(self, engine: RuleEngine) -> None:
        self.engine = engine
        self._classify = _import_classify()

    @classmethod
    def for_station(cls, simulated: bool) -> "ConditionsRules":
        """Rules with the right outputs: fake ones in simulated mode, GPIO on the Pi.

        DEPENDENCY(#10): ``GpioActuators`` should wrap the #10 drivers instead
        of opening the pins itself (see rules/outputs.py).
        """
        actuators: Actuators = RecordingActuators() if simulated else GpioActuators()
        return cls(RuleEngine(actuators))

    def on_reading(self, reading: Mapping) -> Trigger | None:
        """Call after every reading. ``reading`` follows docs/schemas/sensor-reading.

        Returns the trigger when the actuators changed, ``None`` otherwise.

        DEPENDENCY(#37): the air-quality index and the UV forecast are not
        passed yet; when the external data is available on the station, pass
        them to ``classify`` here.
        DEPENDENCY(#35): while the game reveals a round it must have priority
        over this signal; add ``engine.pause()``/``resume()`` there and skip
        the update while paused.
        """
        verdict = self._classify(reading)
        return self.engine.update(verdict.level.value, [r.code for r in verdict.reasons])
