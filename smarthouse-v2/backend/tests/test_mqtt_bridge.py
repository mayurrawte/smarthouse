import asyncio
import json
import pytest
from app.topics import config_topic, telemetry_topic, status_topic, parse_device_topic
from app.mqtt_bridge import parse_telemetry, parse_status, MqttBridge

def test_topic_builders():
    assert config_topic("d1") == "smarthouse/v2/d1/config"
    assert telemetry_topic("d1") == "smarthouse/v2/d1/telemetry"
    assert status_topic("d1") == "smarthouse/v2/d1/status"

def test_parse_device_topic():
    assert parse_device_topic("smarthouse/v2/d1/telemetry") == "d1"
    assert parse_device_topic("garbage") is None

def test_parse_telemetry_ok():
    out = parse_telemetry("smarthouse/v2/d1/telemetry", b'{"readings": {"soil1": 800}}')
    assert out == ("d1", {"readings": {"soil1": 800}})

def test_parse_telemetry_bad_json_returns_none():
    assert parse_telemetry("smarthouse/v2/d1/telemetry", b"not json") is None

def test_publish_config_uses_fake_client():
    sent = {}

    class FakeClient:
        async def publish(self, topic, payload, qos=0, retain=False):
            sent["topic"] = topic
            sent["payload"] = payload
            sent["qos"] = qos
            sent["retain"] = retain

    bridge = MqttBridge("localhost", 1883, on_telemetry=None)
    bridge._client = FakeClient()
    bridge.connected = True
    asyncio.run(bridge.publish_config("d1", {"device_id": "d1", "name": "x"}))
    assert sent["topic"] == "smarthouse/v2/d1/config"
    assert json.loads(sent["payload"])["device_id"] == "d1"
    assert sent["retain"] is True
    assert sent["qos"] == 1

def test_publish_config_when_disconnected_raises():
    bridge = MqttBridge("localhost", 1883, on_telemetry=None)
    with pytest.raises(RuntimeError):
        asyncio.run(bridge.publish_config("d1", {}))

def test_publish_config_disconnected_with_stale_client_raises():
    bridge = MqttBridge("localhost", 1883, on_telemetry=None)
    bridge._client = object()  # a stale client is present...
    bridge.connected = False   # ...but we are not connected
    with pytest.raises(RuntimeError):
        asyncio.run(bridge.publish_config("d1", {}))

def test_parse_status_ok():
    assert parse_status("smarthouse/v2/d1/status", b"online") == ("d1", "online")

def test_parse_status_bad_topic():
    assert parse_status("garbage", b"online") is None

def test_parse_status_bad_payload():
    assert parse_status("smarthouse/v2/d1/status", b"\xff\xfe") is None

def test_parse_status_wrong_suffix():
    assert parse_status("smarthouse/v2/d1/telemetry", b"online") is None
