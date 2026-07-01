"""Virtual Canopy device. Subscribes to its config over MQTT and
publishes telemetry obeying the shared rule engine. No hardware required.

Usage (from the backend project so the shared venv + app package resolve):
  cd ../backend && uv run python ../sim/virtual_device.py <device_id> \
      [--host test.mosquitto.org] [--port 1883]
"""

import argparse
import asyncio
import json
import os
import random
import sys

# Import the shared backend brain.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import aiomqtt  # noqa: E402
from app.rules import evaluate  # noqa: E402
from app.schemas import DeviceConfig  # noqa: E402
from app.topics import cmd_topic, config_topic, status_topic, telemetry_topic  # noqa: E402

_rng = random.Random(1234)


def fake_readings(config: DeviceConfig, prev: dict) -> dict:
    """Deterministic-ish sensor simulation; random-walk within bounds."""
    out = {}
    for key in config.reading_keys():
        if key.endswith(".temp"):
            base = prev.get(key, 22.0)
            out[key] = max(-20.0, min(60.0, base + _rng.uniform(-0.5, 0.5)))
        elif key.endswith(".humidity"):
            base = prev.get(key, 55.0)
            out[key] = max(0.0, min(100.0, base + _rng.uniform(-1.0, 1.0)))
        else:  # soil moisture (ESP8266 ADC 0..1023)
            base = prev.get(key, 600.0)
            out[key] = max(0.0, min(1023.0, base + _rng.uniform(-15.0, 15.0)))
    return out


async def main(device_id: str, host: str, port: int):
    config: DeviceConfig | None = None
    readings: dict = {}
    state: dict = {}
    overrides: dict = {}  # {actuator_id: "on"|"off"} — manual override wins over rules

    async with aiomqtt.Client(
        host,
        port,
        will=aiomqtt.Will(status_topic(device_id), b"offline", qos=1, retain=True),
    ) as client:
        await client.publish(status_topic(device_id), b"online", qos=1, retain=True)
        await client.subscribe(config_topic(device_id))
        await client.subscribe(cmd_topic(device_id))
        print(f"virtual device {device_id} online; waiting for config…")

        async def loop():
            nonlocal readings, state
            while True:
                if config is not None:
                    readings = fake_readings(config, readings)
                    state = evaluate(config, readings, state)
                    for actuator, mode in overrides.items():  # override beats the rules
                        if actuator in state:
                            state[actuator] = mode == "on"
                    payload = {"readings": readings, "actuators": state}
                    await client.publish(telemetry_topic(device_id), json.dumps(payload))
                    print("published", payload)
                await asyncio.sleep(config.report_interval_s if config else 5)

        task = asyncio.create_task(loop())
        async for message in client.messages:
            if str(message.topic).endswith("/cmd"):
                try:
                    overrides = json.loads(message.payload) or {}
                    print("overrides:", overrides)
                except Exception as exc:
                    print("ignoring bad command:", exc)
                continue
            try:
                config = DeviceConfig.model_validate(json.loads(message.payload))
                print("received config:", config.name)
            except Exception as exc:  # keep last good config (fail-safe)
                print("ignoring bad config:", exc)
        task.cancel()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("device_id")
    p.add_argument("--host", default=os.getenv("MQTT_BROKER_HOST", "test.mosquitto.org"))
    p.add_argument("--port", type=int, default=int(os.getenv("MQTT_BROKER_PORT", "1883")))
    args = p.parse_args()
    asyncio.run(main(args.device_id, args.host, args.port))
