"""Integration point between the station daemon and the actuator rules (#22).

The daemon (station/daemon/mqtt_daemon.py, #17) creates one ``ConditionsRules``
at start-up and calls ``on_reading(reading)`` after every telemetry reading:

    rules = ConditionsRules.for_station(simulated=...)
    rules.on_reading(reading)          # reading follows docs/schemas/sensor-reading

``on_reading`` classifies the reading with the walk-conditions verdict (#21)
and feeds the rule engine, which drives the LED and the buzzer. It never
blocks and never raises because of the hardware.

Pending dependencies (search the code for ``DEPENDENCY(#``; full table in
docs/actuator-rules.md): the LED and buzzer drivers (#10), game feedback
priority (#35) and external data (#37).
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

    The backend is not installed as a package in the station's venv: the
    systemd service (deploy/systemd/nature-guess-station.service, #40) runs from
    the checkout, and ``deploy/install.sh`` only installs its requirements. So
    when the import fails we add ``backend/`` of this repository to ``sys.path``.
    That is how ``classify`` is found on the Pi.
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
        """Rules with the right outputs: GPIO on the Pi, fake ones otherwise.

        If the GPIO outputs cannot be opened (a laptop, a missing library, a pin
        in use), the rules still run with fake outputs and say so in the log,
        like the sensors fall back to simulated values in ``auto`` mode.

        DEPENDENCY(#10): ``GpioActuators`` should wrap the #10 drivers instead
        of opening the pins itself (see rules/outputs.py).
        """
        actuators: Actuators
        if simulated:
            actuators = RecordingActuators()
        else:
            try:
                actuators = GpioActuators()
            except Exception as error:  # noqa: BLE001 - ImportError, pin factory errors...
                log.warning("LED/buzzer not available (%s): rules run with simulated outputs", error)
                actuators = RecordingActuators()
        return cls(RuleEngine(actuators))

    def on_reading(self, reading: Mapping) -> Trigger | None:
        """Call after every reading. Returns the trigger when the actuators changed.

        DEPENDENCY(#37): the air-quality index and the UV forecast are not
        passed yet; when the external data is available on the station, pass
        them to ``classify`` here.
        DEPENDENCY(#35): while the game reveals a round it must have priority
        over this signal; add ``engine.pause()``/``resume()`` there and skip
        the update while paused.
        """
        verdict = self._classify(reading)
        return self.engine.update(verdict.level.value, [r.code for r in verdict.reasons])

    def close(self) -> None:
        """Switch the LED and buzzer off and release the pins."""
        close = getattr(self.engine.actuators, "close", None)
        if close:
            close()
