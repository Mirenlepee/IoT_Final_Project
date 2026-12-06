"""GpioActuators against gpiozero's mock pins: the real GPIO code, without a Pi."""

import time

import pytest

gpiozero = pytest.importorskip("gpiozero")
from gpiozero.pins.mock import MockFactory  # noqa: E402

from station.rules import GameFeedback, GpioActuators, RuleEngine  # noqa: E402
from station.rules.outputs import BUZZER_PIN, LED_PIN  # noqa: E402


@pytest.fixture
def factory():
    return MockFactory()


@pytest.fixture
def gpio(factory):
    actuators = GpioActuators(pin_factory=factory)
    yield actuators
    actuators.close()


def wait_for(predicate, timeout=1.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_led_on_and_off(gpio, factory):
    gpio.set_led("on")
    assert factory.pin(LED_PIN).state is True
    gpio.set_led("off")
    assert factory.pin(LED_PIN).state is False


def test_blink_runs_in_the_background(gpio, factory):
    start = time.monotonic()
    gpio.set_led("blink_fast")
    assert time.monotonic() - start < 0.1  # did not block
    pin = factory.pin(LED_PIN)
    assert wait_for(lambda: pin.state is True)
    assert wait_for(lambda: pin.state is False)


def test_beep_does_not_block_and_toggles_the_buzzer(gpio, factory):
    start = time.monotonic()
    gpio.play("beep_twice")
    assert time.monotonic() - start < 0.1
    pin = factory.pin(BUZZER_PIN)
    assert wait_for(lambda: pin.state is True)


@pytest.mark.parametrize("call, value", [("set_led", "rainbow"), ("play", "siren")])
def test_unknown_mode_is_rejected(gpio, call, value):
    with pytest.raises(ValueError):
        getattr(gpio, call)(value)


def test_engine_drives_the_gpio_pins(gpio, factory):
    engine = RuleEngine(gpio)
    engine.update("poor")
    assert factory.pin(LED_PIN).state is True
    assert wait_for(lambda: factory.pin(BUZZER_PIN).state is True)


def test_every_game_feedback_pattern_runs_on_the_gpio_pins(gpio, factory):
    engine = RuleEngine(gpio)
    feedback = GameFeedback(engine, hold_s=5.0)
    try:
        for result in ("whisperer", "hit", "miss"):
            assert feedback.handle(result) is True  # LED mode and sound exist for the real pins
    finally:
        feedback.close()


def test_game_feedback_with_a_real_timer_goes_back_to_the_conditions(gpio, factory):
    engine = RuleEngine(gpio)
    engine.update("good")                              # LED off
    feedback = GameFeedback(engine, hold_s=0.2)
    try:
        feedback.handle("hit")
        assert factory.pin(LED_PIN).state is True      # shown at once
        assert wait_for(lambda: factory.pin(LED_PIN).state is False, timeout=2.0)  # and gone after 0.2 s
    finally:
        feedback.close()
