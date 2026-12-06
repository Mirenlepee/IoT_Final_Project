"""Actuator outputs used by the rule engine: the LED and the buzzer.

The engine only talks to the small ``Actuators`` interface below, so it can be
tested without hardware (``RecordingActuators``) and run on the Pi with
``GpioActuators``. Pins come from docs/hardware.md: the LED of the Red LED
Button on D5 (GPIO5) and the buzzer on D18 (GPIO18).

DEPENDENCY(#10): the LED and buzzer drivers of #10 (planned in
``station/actuators/``) do not exist yet. When they land, ``GpioActuators``
should delegate to them instead of creating its own gpiozero devices; the
``Actuators`` interface and the engine do not change.
"""

from __future__ import annotations

import logging
from typing import Protocol

log = logging.getLogger("station.rules.outputs")

# LED modes: name -> (on seconds, off seconds) for blinking, or None for steady.
LED_MODES: dict[str, tuple[float, float] | None] = {
    "off": None,
    "on": None,
    "blink_slow": (1.0, 1.0),
    "blink_fast": (0.2, 0.2),
}

# Sounds: name -> (on seconds, off seconds, repetitions).
SOUNDS: dict[str, tuple[float, float, int]] = {
    "beep_once": (0.15, 0.15, 1),
    "beep_twice": (0.15, 0.15, 2),
    "beep_thrice": (0.1, 0.1, 3),  # Nature Whisperer (game feedback, #35)
    "beep_long": (0.6, 0.0, 1),
}

LED_PIN = 5      # D5, SIG1 of the Red LED Button (docs/hardware.md)
BUZZER_PIN = 18  # D18


class Actuators(Protocol):
    """What the rule engine needs from the hardware. Calls must not block."""

    def set_led(self, mode: str) -> None: ...

    def play(self, sound: str) -> None: ...


class RecordingActuators:
    """Fake actuators: remember every call. For tests and the simulated mode."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def set_led(self, mode: str) -> None:
        self.calls.append(("led", mode))
        log.info("[simulated] LED %s", mode)

    def play(self, sound: str) -> None:
        self.calls.append(("sound", sound))
        log.info("[simulated] buzzer %s", sound)


class GpioActuators:
    """Real LED and buzzer through gpiozero (lgpio backend on the Pi 5).

    gpiozero runs blinking and beeping in background threads, so no call here
    blocks the daemon loop. ``pin_factory`` lets the tests use gpiozero's
    ``MockFactory`` instead of real pins.

    DEPENDENCY(#10): the buzzer is driven on/off (gpiozero ``Buzzer``), which
    is right for an active buzzer. Whether ours is active or passive is an open
    question of docs/hardware.md, answered by #10; a passive one would need
    ``TonalBuzzer`` here.
    """

    def __init__(self, led_pin: int = LED_PIN, buzzer_pin: int = BUZZER_PIN, pin_factory=None) -> None:
        from gpiozero import LED, Buzzer  # imported here so the rest works without gpiozero

        self.led = LED(led_pin, pin_factory=pin_factory)
        self.buzzer = Buzzer(buzzer_pin, pin_factory=pin_factory)

    def set_led(self, mode: str) -> None:
        if mode not in LED_MODES:
            raise ValueError(f"unknown LED mode: {mode}")
        if mode == "off":
            self.led.off()
        elif mode == "on":
            self.led.on()
        else:
            blink = LED_MODES[mode]
            assert blink is not None  # every mode other than off/on blinks
            on_time, off_time = blink
            self.led.blink(on_time=on_time, off_time=off_time, background=True)

    def play(self, sound: str) -> None:
        if sound not in SOUNDS:
            raise ValueError(f"unknown sound: {sound}")
        on_time, off_time, times = SOUNDS[sound]
        self.buzzer.beep(on_time=on_time, off_time=off_time, n=times, background=True)

    def close(self) -> None:
        """Switch everything off and release the pins."""
        self.led.close()
        self.buzzer.close()
