"""Publish station sensor readings over MQTT.

The daemon is the only process that owns the station hardware. It publishes
telemetry every 10 seconds and answers fresh measurement requests from the API.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock
from typing import Any, Mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from station.sensors import StationConfig, build_all, median
from station.health import read_pi_health

logger = logging.getLogger(__name__)

FIELD_BY_KIND = {
    "light": ("light",),
    "temperature_humidity": ("temperature", "humidity"),
    "ultrasonic": ("distance",),
}


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class DaemonConfig:
    station_id: str = "station-01"
    spot_id: str = "dona-casilda"
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    sample_count: int = 5
    health_interval_s: float = 60.0
    # Actuator rules (#22): walk conditions drive the LED and the buzzer.
    rules_enabled: bool = True
    # Game feedback (#35): the LED and buzzer react to the player's round. Needs the rules.
    feedback_enabled: bool = True
    feedback_hold_s: float = 3.0
    sensor: StationConfig = field(default_factory=StationConfig)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "DaemonConfig":
        env = os.environ if environ is None else environ
        username = env.get("MQTT_USERNAME", "").strip() or None
        password = env.get("MQTT_PASSWORD", "").strip() or None
        config = cls(
            station_id=env.get("STATION_ID", "station-01").strip(),
            spot_id=env.get("STATION_SPOT_ID", "dona-casilda").strip(),
            mqtt_host=env.get("MQTT_HOST", "127.0.0.1").strip(),
            mqtt_port=int(env.get("MQTT_PORT", "1883")),
            mqtt_username=username,
            mqtt_password=password,
            sample_count=int(env.get("STATION_SAMPLE_COUNT", "5")),
            health_interval_s=float(env.get("STATION_HEALTH_INTERVAL_S", "60")),
            rules_enabled=env.get("STATION_RULES", "1").strip().lower() not in ("0", "false", "no", "off"),
            feedback_enabled=env.get("STATION_FEEDBACK", "1").strip().lower() not in ("0", "false", "no", "off"),
            feedback_hold_s=float(env.get("STATION_FEEDBACK_SECONDS", "3")),
            sensor=StationConfig.from_env(env),
        )
        if config.sample_count < 1:
            raise ValueError("STATION_SAMPLE_COUNT must be at least 1")
        if config.health_interval_s <= 0:
            raise ValueError("STATION_HEALTH_INTERVAL_S must be positive")
        if config.feedback_hold_s <= 0:
            raise ValueError("STATION_FEEDBACK_SECONDS must be positive")
        return config


class StationDaemon:
    """Hardware sampler and MQTT message handler."""

    def __init__(self, config: DaemonConfig, sensors: Mapping[str, Any] | None = None, rules: Any = None):
        self.config = config
        self.sensors = dict(sensors or build_all(config.sensor))
        # The telemetry loop and the measure requests run in different threads,
        # and two of them timing the same wire would spoil both readings.
        self._sensor_locks = {kind: Lock() for kind in self.sensors}
        self.seq = 0
        self._stop = Event()
        self._mqtt = None
        # Actuator rules (#22). Tests pass their own; None + rules_enabled builds the real ones.
        self.rules = rules if rules is not None else self._build_rules()

    def _build_rules(self) -> Any:
        if not self.config.rules_enabled:
            return None
        try:
            from station.rules.hook import ConditionsRules

            return ConditionsRules.for_station(
                simulated=self.config.sensor.mode == "simulated",
                feedback_hold_s=self.config.feedback_hold_s,
            )
        except Exception as exc:  # noqa: BLE001 - the rules must never stop the telemetry
            logger.warning("Actuator rules disabled: %s", exc)
            return None

    def apply_rules(self, reading: dict[str, Any]) -> None:
        """Feed a reading to the actuator rules; a failure is logged, never raised."""
        if self.rules is None:
            return
        try:
            self.rules.on_reading(reading)
        except Exception:  # noqa: BLE001 - a broken LED must not stop the telemetry
            logger.exception("Actuator rules failed on reading %s", reading.get("seq"))

    @property
    def listens_to_feedback(self) -> bool:
        """The game feedback needs the actuator rules (they own the LED and the buzzer)."""
        return self.rules is not None and self.config.feedback_enabled

    def handle_feedback(self, payload: bytes | str) -> None:
        """Show the result of the player's round on the LED and buzzer (#35). Never raises."""
        if not self.listens_to_feedback:
            return
        try:
            result = json.loads(payload)["result"]
            self.rules.on_game_feedback(result)
        except (KeyError, TypeError, ValueError):  # JSONDecodeError is a ValueError
            logger.warning("Invalid feedback command: %r", payload)
        except Exception:  # noqa: BLE001 - a broken LED must not stop the daemon
            logger.exception("Game feedback failed")

    def build_reading(self, only: str | None = None) -> dict[str, Any]:
        """One reading of every sensor, or just of the one that measures ``only``."""
        values: dict[str, float | None] = {
            "temperature": None,
            "humidity": None,
            "light": None,
            "distance": None,
        }
        status: dict[str, str] = {
            "temperature": "unavailable",
            "humidity": "unavailable",
            "light": "unavailable",
            "distance": "unavailable",
        }

        for kind, sensor in self.sensors.items():
            field_names = FIELD_BY_KIND[kind]
            if only is not None and only not in field_names:
                continue
            samples: dict[str, list[float]] = {field: [] for field in field_names}
            field_status: dict[str, str] = {field: "unavailable" for field in field_names}

            with self._sensor_locks[kind]:
                for _ in range(self.config.sample_count):
                    reading = sensor.read()
                    if reading.valid:
                        for field in field_names:
                            if field in reading.fields:
                                samples[field].append(float(reading.fields[field]))
                    else:
                        for field in field_names:
                            field_status[field] = classify_error(reading.error)

            for field in field_names:
                if samples[field]:
                    values[field] = round(median(samples[field]), 1)
                    status[field] = "ok"
                else:
                    status[field] = field_status[field]

        payload = {
            "v": 1,
            "station_id": self.config.station_id,
            "spot_id": self.config.spot_id,
            "ts": utc_timestamp(),
            "seq": self.seq,
            "simulated": self.config.sensor.mode == "simulated" or any(
                sensor.__class__.__name__ == "SimulatedSensor" for sensor in self.sensors.values()
            ),
            "values": values,
            "status": status,
        }
        self.seq += 1
        return payload

    def close(self) -> None:
        self._stop.set()
        for sensor in self.sensors.values():
            sensor.close()
        if self.rules is not None:
            self.rules.close()

    def run(self) -> int:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            logger.error("paho-mqtt is not installed")
            return 2

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self._mqtt = client
        base_topic = f"nature-guess/v1/{self.config.station_id}"
        client.will_set(f"{base_topic}/status", json.dumps({"state": "offline", "ts": utc_timestamp()}), qos=1, retain=True)

        if self.config.mqtt_username:
            client.username_pw_set(self.config.mqtt_username, self.config.mqtt_password)

        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code != 0:
                logger.error("MQTT connection failed: %s", reason_code)
                return
            client.subscribe(f"{base_topic}/cmd/measure", qos=1)
            if self.listens_to_feedback:
                client.subscribe(f"{base_topic}/cmd/feedback", qos=1)
            client.publish(f"{base_topic}/status", json.dumps({"state": "online", "ts": utc_timestamp()}), qos=1, retain=True)
            logger.info("MQTT connected to %s:%s", self.config.mqtt_host, self.config.mqtt_port)

        def on_message(client, userdata, message):
            if message.topic.endswith("/cmd/feedback"):
                self.handle_feedback(message.payload)
                return
            try:
                command = json.loads(message.payload.decode("utf-8"))
                request_id = command["request_id"]
                quantity = command["quantity"]
                if quantity not in ("temperature", "humidity", "light", "distance"):
                    raise ValueError("unknown quantity")
                # Only the sensor asked for: the API waits 3 s for the reply.
                reading = self.build_reading(only=quantity)
                reading["request_id"] = request_id
                reading["values"] = {
                    "temperature": reading["values"]["temperature"] if quantity == "temperature" else None,
                    "humidity": reading["values"]["humidity"] if quantity == "humidity" else None,
                    "light": reading["values"]["light"] if quantity == "light" else None,
                    "distance": reading["values"]["distance"] if quantity == "distance" else None,
                }
                reading["status"] = {
                    "temperature": "ok" if quantity == "temperature" and reading["status"]["temperature"] == "ok" else (
                        reading["status"]["temperature"] if quantity == "temperature" else "unavailable"
                    ),
                    "humidity": "ok" if quantity == "humidity" and reading["status"]["humidity"] == "ok" else (
                        reading["status"]["humidity"] if quantity == "humidity" else "unavailable"
                    ),
                    "light": "ok" if quantity == "light" and reading["status"]["light"] == "ok" else (
                        reading["status"]["light"] if quantity == "light" else "unavailable"
                    ),
                    "distance": "ok" if quantity == "distance" and reading["status"]["distance"] == "ok" else (
                        reading["status"]["distance"] if quantity == "distance" else "unavailable"
                    ),
                }
                client.publish(
                    f"{base_topic}/reply/measure",
                    json.dumps(reading),
                    qos=1,
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                logger.warning("Invalid measure command: %s", exc)

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect(self.config.mqtt_host, self.config.mqtt_port, keepalive=30)
        client.loop_start()

        def stop(signum, frame):
            self._stop.set()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)

        try:
            last_health = time.monotonic() - self.config.health_interval_s
            while not self._stop.wait(timeout=self.config.sensor.sample_interval_s):
                reading = self.build_reading()
                client.publish(f"{base_topic}/telemetry", json.dumps(reading), qos=0)
                self.apply_rules(reading)

                now = time.monotonic()
                if now - last_health >= self.config.health_interval_s:
                    health = {
                        "station_id": self.config.station_id,
                        "ts": utc_timestamp(),
                        **read_pi_health(),
                    }
                    client.publish(f"{base_topic}/health", json.dumps(health), qos=0)
                    last_health = now
        finally:
            client.publish(f"{base_topic}/status", json.dumps({"state": "offline", "ts": utc_timestamp()}), qos=1, retain=True)
            client.disconnect()
            client.loop_stop()
            self.close()
        return 0


def classify_error(error: str | None) -> str:
    if not error:
        return "error"
    lowered = error.lower()
    if "outside" in lowered or "range" in lowered or "saturated" in lowered:
        return "out_of_range"
    return "error"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("auto", "hardware", "simulated"), default=None)
    parser.add_argument("--once", action="store_true", help="sample and print one JSON reading, then exit")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        config = DaemonConfig.from_env()
        if args.mode:
            config = replace(config, sensor=replace(config.sensor, mode=args.mode))
        daemon = StationDaemon(config)
        if args.once:
            print(json.dumps(daemon.build_reading()))
            daemon.close()
            return 0
        return daemon.run()
    except (OSError, ValueError) as exc:
        logger.error("%s", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
