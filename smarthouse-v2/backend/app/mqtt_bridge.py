import asyncio
import json
import logging

import aiomqtt

from .topics import BASE, config_topic, parse_device_topic

log = logging.getLogger("mqtt_bridge")


def parse_telemetry(topic: str, payload: bytes) -> tuple[str, dict] | None:
    """Pure: (device_id, dict) or None on bad topic/payload."""
    device_id = parse_device_topic(topic)
    if device_id is None:
        return None
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return None
    return device_id, data


class MqttBridge:
    def __init__(self, host: str, port: int, on_telemetry):
        self.host = host
        self.port = port
        self.on_telemetry = on_telemetry  # async callable(device_id, payload)
        self._client = None
        self.connected = False

    async def run(self):
        """Connect, subscribe to all telemetry, dispatch to on_telemetry.
        Reconnects forever with backoff so a broker hiccup never crashes the app.
        """
        while True:
            try:
                async with aiomqtt.Client(self.host, self.port) as client:
                    self._client = client
                    self.connected = True
                    await client.subscribe(f"{BASE}/+/telemetry")
                    log.info("MQTT bridge connected to %s:%s", self.host, self.port)
                    async for message in client.messages:
                        parsed = parse_telemetry(str(message.topic), message.payload)
                        if parsed is None:
                            continue
                        device_id, data = parsed
                        if self.on_telemetry is not None:
                            try:
                                await self.on_telemetry(device_id, data)
                            except Exception:
                                log.exception("on_telemetry handler failed for %s", device_id)
            except aiomqtt.MqttError as exc:
                log.warning("MQTT bridge disconnected: %s; retrying in 5s", exc)
                self.connected = False
                self._client = None
                await asyncio.sleep(5)

    async def publish_config(self, device_id: str, config: dict):
        if not self.connected or self._client is None:
            raise RuntimeError("MQTT bridge not connected")
        await self._client.publish(
            config_topic(device_id), json.dumps(config), qos=1, retain=True
        )
