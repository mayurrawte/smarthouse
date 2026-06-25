# smarthouse-v2 Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the config-driven micro-climate/irrigation **platform** — a FastAPI backend (config store + validator + MQTT bridge + REST API), a static web dashboard, and a virtual device simulator — fully testable without any hardware.

**Architecture:** A device's behavior is defined by a per-device JSON config (sensors, actuators, rules). The backend validates and stores configs, publishes them retained over MQTT, ingests telemetry into SQLite, and serves a static dashboard. A pure-function rule engine (`evaluate`) is the shared brain, reused by the simulator. The ESP8266 firmware is a separate follow-up plan that mirrors this rule engine.

**Tech Stack:** Python 3.11+, FastAPI, uvicorn, SQLModel (SQLAlchemy + pydantic v2), aiomqtt, pytest, vanilla HTML/JS. Public MQTT test broker (env-configurable).

## Global Constraints

- Python >= 3.11 (uses `list[str]` / `X | None` builtin generics).
- pydantic v2 (`model_validator`, `model_validate`, `model_dump`).
- All code lives under `smarthouse-v2/`. Backend package root is `smarthouse-v2/backend/`; tests in `smarthouse-v2/backend/tests/`.
- MQTT topic base is exactly `smarthouse/v2`. Topics: `smarthouse/v2/<device_id>/config` (retained), `.../telemetry`, `.../status` (LWT retained).
- Broker endpoint comes from env `MQTT_BROKER_HOST` (default `test.mosquitto.org`) and `MQTT_BROKER_PORT` (default `1883`). Never hardcode a broker host in source.
- Config schema (`DeviceConfig` in `app/schemas.py`) is the single source of truth for validation; the API and simulator both import it. Do not duplicate validation logic.
- Rule engine is a pure function `evaluate(config, readings, prev_state) -> dict[str, bool]` with no I/O.
- All `git` commands run from the repo root `/Users/mayurrawte/thepsygeek/smarthouse` on branch `smarthouse-v2`. Run `pytest` from `smarthouse-v2/backend`.

---

### Task 1: Backend scaffold + config schema

**Files:**
- Create: `smarthouse-v2/backend/requirements.txt`
- Create: `smarthouse-v2/backend/app/__init__.py`
- Create: `smarthouse-v2/backend/app/schemas.py`
- Create: `smarthouse-v2/backend/tests/__init__.py`
- Create: `smarthouse-v2/backend/tests/test_schemas.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `SensorCfg`, `ActuatorCfg`, `RuleCfg`, `DeviceConfig` (pydantic models). `DeviceConfig` has fields `device_id: str`, `name: str`, `report_interval_s: int = 10`, `sensors: list[SensorCfg]`, `actuators: list[ActuatorCfg]`, `rules: list[RuleCfg]`, and method `reading_keys() -> set[str]`. `RuleCfg` fields: `id, input, actuator, when` (`"above"|"below"|"between"`), `on_threshold, off_threshold, low, high` (all optional floats). Invalid configs raise `pydantic.ValidationError`.

- [ ] **Step 1: Create requirements.txt**

```
fastapi>=0.110
uvicorn[standard]>=0.29
sqlmodel>=0.0.16
aiomqtt>=2.0
pydantic>=2.6
httpx>=0.27
pytest>=8.0
```

- [ ] **Step 2: Create empty package files**

Create `smarthouse-v2/backend/app/__init__.py` (empty) and `smarthouse-v2/backend/tests/__init__.py` (empty).

- [ ] **Step 3: Write the failing tests**

Create `smarthouse-v2/backend/tests/test_schemas.py`:

```python
import pytest
from pydantic import ValidationError
from app.schemas import DeviceConfig

VALID = {
    "device_id": "dev1", "name": "Greenhouse 1", "report_interval_s": 10,
    "sensors": [
        {"id": "soil1", "type": "soil_moisture", "pin": "A0"},
        {"id": "dht1", "type": "dht", "pin": "D4", "metrics": ["temp", "humidity"]},
    ],
    "actuators": [
        {"id": "pump", "type": "relay", "pin": "D1", "active_high": True},
        {"id": "fan", "type": "relay", "pin": "D2", "active_high": True},
    ],
    "rules": [
        {"id": "irrigate", "input": "soil1", "actuator": "pump",
         "when": "above", "on_threshold": 750, "off_threshold": 700},
        {"id": "cool", "input": "dht1.humidity", "actuator": "fan",
         "when": "above", "on_threshold": 60, "off_threshold": 50},
    ],
}

def test_valid_config_parses():
    cfg = DeviceConfig.model_validate(VALID)
    assert cfg.device_id == "dev1"
    assert len(cfg.rules) == 2

def test_reading_keys_expands_dht_metrics():
    cfg = DeviceConfig.model_validate(VALID)
    assert cfg.reading_keys() == {"soil1", "dht1.temp", "dht1.humidity"}

def test_rule_referencing_unknown_actuator_rejected():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "soil1", "actuator": "nope",
         "when": "above", "on_threshold": 750, "off_threshold": 700}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)

def test_rule_referencing_unknown_input_rejected():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "ghost", "actuator": "pump",
         "when": "above", "on_threshold": 750, "off_threshold": 700}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)

def test_two_rules_same_actuator_rejected():
    bad = {**VALID, "rules": [
        {"id": "a", "input": "soil1", "actuator": "pump",
         "when": "above", "on_threshold": 750, "off_threshold": 700},
        {"id": "b", "input": "dht1.humidity", "actuator": "pump",
         "when": "above", "on_threshold": 60, "off_threshold": 50}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)

def test_above_requires_on_ge_off():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "soil1", "actuator": "pump",
         "when": "above", "on_threshold": 700, "off_threshold": 750}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)

def test_below_requires_on_le_off():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "soil1", "actuator": "pump",
         "when": "below", "on_threshold": 750, "off_threshold": 700}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)

def test_between_requires_low_le_high():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "dht1.temp", "actuator": "pump",
         "when": "between", "low": 30, "high": 20}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_schemas.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.schemas'` (or import error).

- [ ] **Step 5: Implement the schema**

Create `smarthouse-v2/backend/app/schemas.py`:

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


class SensorCfg(BaseModel):
    id: str
    type: Literal["soil_moisture", "dht"]
    pin: str
    metrics: Optional[list[str]] = None


class ActuatorCfg(BaseModel):
    id: str
    type: Literal["relay"]
    pin: str
    active_high: bool = True


class RuleCfg(BaseModel):
    id: str
    input: str
    actuator: str
    when: Literal["above", "below", "between"]
    on_threshold: Optional[float] = None
    off_threshold: Optional[float] = None
    low: Optional[float] = None
    high: Optional[float] = None


class DeviceConfig(BaseModel):
    device_id: str
    name: str
    report_interval_s: int = 10
    sensors: list[SensorCfg] = Field(default_factory=list)
    actuators: list[ActuatorCfg] = Field(default_factory=list)
    rules: list[RuleCfg] = Field(default_factory=list)

    def reading_keys(self) -> set[str]:
        keys: set[str] = set()
        for s in self.sensors:
            if s.type == "dht":
                for m in (s.metrics or []):
                    keys.add(f"{s.id}.{m}")
            else:
                keys.add(s.id)
        return keys

    @model_validator(mode="after")
    def _validate_references(self):
        actuator_ids = [a.id for a in self.actuators]
        if len(actuator_ids) != len(set(actuator_ids)):
            raise ValueError("duplicate actuator id")
        sensor_ids = [s.id for s in self.sensors]
        if len(sensor_ids) != len(set(sensor_ids)):
            raise ValueError("duplicate sensor id")

        keys = self.reading_keys()
        driven: set[str] = set()
        for r in self.rules:
            if r.actuator not in actuator_ids:
                raise ValueError(f"rule {r.id}: unknown actuator {r.actuator}")
            if r.input not in keys:
                raise ValueError(f"rule {r.id}: unknown input {r.input}")
            if r.actuator in driven:
                raise ValueError(f"actuator {r.actuator} driven by multiple rules")
            driven.add(r.actuator)

            if r.when in ("above", "below"):
                if r.on_threshold is None or r.off_threshold is None:
                    raise ValueError(f"rule {r.id}: on_threshold and off_threshold required for '{r.when}'")
                if r.when == "above" and r.on_threshold < r.off_threshold:
                    raise ValueError(f"rule {r.id}: 'above' requires on_threshold >= off_threshold")
                if r.when == "below" and r.on_threshold > r.off_threshold:
                    raise ValueError(f"rule {r.id}: 'below' requires on_threshold <= off_threshold")
            else:  # between
                if r.low is None or r.high is None:
                    raise ValueError(f"rule {r.id}: low and high required for 'between'")
                if r.low > r.high:
                    raise ValueError(f"rule {r.id}: low must be <= high")
        return self
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_schemas.py -v`
Expected: PASS (8 passed).

- [ ] **Step 7: Commit**

```bash
git add smarthouse-v2/backend/requirements.txt smarthouse-v2/backend/app/__init__.py smarthouse-v2/backend/app/schemas.py smarthouse-v2/backend/tests/__init__.py smarthouse-v2/backend/tests/test_schemas.py
git commit -m "feat(backend): add config schema with validation"
```

---

### Task 2: Rule engine (pure function)

**Files:**
- Create: `smarthouse-v2/backend/app/rules.py`
- Create: `smarthouse-v2/backend/tests/test_rules.py`

**Interfaces:**
- Consumes: `DeviceConfig` from `app.schemas`.
- Produces: `evaluate(config: DeviceConfig, readings: dict[str, float], prev_state: dict[str, bool]) -> dict[str, bool]`. Returns the on/off state for **every** declared actuator. Actuators with no rule default to `False`. Missing readings hold the previous state. `above`/`below` use hysteresis (separate on/off thresholds); `between` turns on inside `[low, high]`.

- [ ] **Step 1: Write the failing tests**

Create `smarthouse-v2/backend/tests/test_rules.py`:

```python
from app.schemas import DeviceConfig
from app.rules import evaluate

def cfg(rules):
    return DeviceConfig.model_validate({
        "device_id": "d", "name": "t",
        "sensors": [
            {"id": "soil1", "type": "soil_moisture", "pin": "A0"},
            {"id": "dht1", "type": "dht", "pin": "D4", "metrics": ["temp", "humidity"]},
        ],
        "actuators": [
            {"id": "pump", "type": "relay", "pin": "D1"},
            {"id": "fan", "type": "relay", "pin": "D2"},
            {"id": "heater", "type": "relay", "pin": "D3"},
        ],
        "rules": rules,
    })

IRRIGATE = {"id": "irr", "input": "soil1", "actuator": "pump",
            "when": "above", "on_threshold": 750, "off_threshold": 700}

def test_above_turns_on_past_on_threshold():
    c = cfg([IRRIGATE])
    state = evaluate(c, {"soil1": 800}, {})
    assert state["pump"] is True

def test_above_stays_off_below_on_threshold():
    c = cfg([IRRIGATE])
    state = evaluate(c, {"soil1": 720}, {})
    assert state["pump"] is False

def test_hysteresis_holds_state_in_deadband():
    c = cfg([IRRIGATE])
    # value 720 is between off(700) and on(750): hold previous
    on_prev = evaluate(c, {"soil1": 720}, {"pump": True})
    off_prev = evaluate(c, {"soil1": 720}, {"pump": False})
    assert on_prev["pump"] is True
    assert off_prev["pump"] is False

def test_above_turns_off_at_off_threshold():
    c = cfg([IRRIGATE])
    state = evaluate(c, {"soil1": 690}, {"pump": True})
    assert state["pump"] is False

def test_below_rule_for_heater():
    rule = {"id": "heat", "input": "dht1.temp", "actuator": "heater",
            "when": "below", "on_threshold": 18, "off_threshold": 21}
    c = cfg([rule])
    assert evaluate(c, {"dht1.temp": 15}, {})["heater"] is True
    assert evaluate(c, {"dht1.temp": 25}, {"heater": True})["heater"] is False

def test_between_rule():
    rule = {"id": "band", "input": "dht1.humidity", "actuator": "fan",
            "when": "between", "low": 40, "high": 60}
    c = cfg([rule])
    assert evaluate(c, {"dht1.humidity": 50}, {})["fan"] is True
    assert evaluate(c, {"dht1.humidity": 70}, {})["fan"] is False

def test_unruled_actuator_defaults_off():
    c = cfg([IRRIGATE])
    state = evaluate(c, {"soil1": 800}, {})
    assert state["fan"] is False
    assert state["heater"] is False

def test_missing_reading_holds_previous():
    c = cfg([IRRIGATE])
    state = evaluate(c, {}, {"pump": True})
    assert state["pump"] is True

def test_all_declared_actuators_present():
    c = cfg([IRRIGATE])
    state = evaluate(c, {"soil1": 800}, {})
    assert set(state.keys()) == {"pump", "fan", "heater"}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_rules.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.rules'`.

- [ ] **Step 3: Implement the rule engine**

Create `smarthouse-v2/backend/app/rules.py`:

```python
from .schemas import DeviceConfig


def evaluate(config: DeviceConfig, readings: dict, prev_state: dict) -> dict:
    """Pure function. Returns {actuator_id: bool} for every declared actuator.

    - above:  on when value >= on_threshold, off when value <= off_threshold,
              else hold previous (hysteresis).
    - below:  on when value <= on_threshold, off when value >= off_threshold,
              else hold previous (hysteresis).
    - between: on when low <= value <= high, off otherwise.
    Missing readings hold the previous state. Unruled actuators default off.
    """
    result = {a.id: bool(prev_state.get(a.id, False)) for a in config.actuators}

    for rule in config.rules:
        value = readings.get(rule.input)
        if value is None:
            continue  # hold previous
        current = result.get(rule.actuator, False)
        if rule.when == "above":
            if value >= rule.on_threshold:
                current = True
            elif value <= rule.off_threshold:
                current = False
        elif rule.when == "below":
            if value <= rule.on_threshold:
                current = True
            elif value >= rule.off_threshold:
                current = False
        else:  # between
            current = rule.low <= value <= rule.high
        result[rule.actuator] = current

    return result
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_rules.py -v`
Expected: PASS (9 passed).

- [ ] **Step 5: Commit**

```bash
git add smarthouse-v2/backend/app/rules.py smarthouse-v2/backend/tests/test_rules.py
git commit -m "feat(backend): add pure-function rule engine with hysteresis"
```

---

### Task 3: Database layer

**Files:**
- Create: `smarthouse-v2/backend/app/models.py`
- Create: `smarthouse-v2/backend/app/db.py`
- Create: `smarthouse-v2/backend/tests/test_models.py`

**Interfaces:**
- Consumes: nothing (stores config as a plain dict / JSON).
- Produces: SQLModel tables `Device(device_id: str PK, name: str, config: dict)` and `Reading(id: int PK, device_id: str, ts: datetime, payload: dict)`. `db.py` exposes `engine`, `init_db()`, `get_session()` (FastAPI dependency generator), and `make_engine(url)` for tests.

- [ ] **Step 1: Write the failing tests**

Create `smarthouse-v2/backend/tests/test_models.py`:

```python
from sqlmodel import Session, select
from app.db import make_engine, init_db
from app.models import Device, Reading

def test_device_roundtrip_with_json_config():
    engine = make_engine("sqlite://")  # in-memory
    init_db(engine)
    with Session(engine) as s:
        s.add(Device(device_id="d1", name="Greenhouse",
                     config={"device_id": "d1", "name": "Greenhouse", "sensors": []}))
        s.commit()
    with Session(engine) as s:
        dev = s.get(Device, "d1")
        assert dev.name == "Greenhouse"
        assert dev.config["sensors"] == []

def test_reading_stores_payload():
    engine = make_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        s.add(Device(device_id="d1", name="x", config={}))
        s.add(Reading(device_id="d1", payload={"readings": {"soil1": 800}, "actuators": {"pump": True}}))
        s.commit()
    with Session(engine) as s:
        rows = s.exec(select(Reading).where(Reading.device_id == "d1")).all()
        assert len(rows) == 1
        assert rows[0].payload["actuators"]["pump"] is True
        assert rows[0].ts is not None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.models'`.

- [ ] **Step 3: Implement models.py**

Create `smarthouse-v2/backend/app/models.py`:

```python
from datetime import datetime
from sqlmodel import SQLModel, Field, Column, JSON


class Device(SQLModel, table=True):
    device_id: str = Field(primary_key=True)
    name: str
    config: dict = Field(default_factory=dict, sa_column=Column(JSON))


class Reading(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    device_id: str = Field(index=True, foreign_key="device.device_id")
    ts: datetime = Field(default_factory=datetime.utcnow)
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
```

- [ ] **Step 4: Implement db.py**

Create `smarthouse-v2/backend/app/db.py`:

```python
import os
from sqlmodel import create_engine, Session, SQLModel


def make_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./smarthouse.db")
engine = make_engine(DATABASE_URL)


def init_db(target_engine=None):
    SQLModel.metadata.create_all(target_engine or engine)


def get_session():
    with Session(engine) as session:
        yield session
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_models.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add smarthouse-v2/backend/app/models.py smarthouse-v2/backend/app/db.py smarthouse-v2/backend/tests/test_models.py
git commit -m "feat(backend): add SQLModel device/reading tables and engine"
```

---

### Task 4: MQTT topics + bridge

**Files:**
- Create: `smarthouse-v2/backend/app/topics.py`
- Create: `smarthouse-v2/backend/app/mqtt_bridge.py`
- Create: `smarthouse-v2/backend/tests/test_mqtt_bridge.py`

**Interfaces:**
- Consumes: nothing from other app modules (pure messaging).
- Produces: `topics.py` with `BASE = "smarthouse/v2"`, `config_topic(id)`, `telemetry_topic(id)`, `status_topic(id)`, and `parse_device_topic(topic) -> str | None`. `mqtt_bridge.py` exposes `parse_telemetry(topic: str, payload: bytes) -> tuple[str, dict] | None` (pure) and class `MqttBridge(host, port, on_telemetry)` with attribute `connected: bool`, coroutine `run()`, and coroutine `publish_config(device_id: str, config: dict)`.

- [ ] **Step 1: Write the failing tests**

Create `smarthouse-v2/backend/tests/test_mqtt_bridge.py`:

```python
import asyncio
import json
import pytest
from app.topics import config_topic, telemetry_topic, status_topic, parse_device_topic
from app.mqtt_bridge import parse_telemetry, MqttBridge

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_mqtt_bridge.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.topics'`.

- [ ] **Step 3: Implement topics.py**

Create `smarthouse-v2/backend/app/topics.py`:

```python
BASE = "smarthouse/v2"


def config_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/config"


def telemetry_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/telemetry"


def status_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/status"


def parse_device_topic(topic: str) -> str | None:
    parts = topic.split("/")
    if len(parts) >= 4 and parts[0] == "smarthouse" and parts[1] == "v2":
        return parts[2]
    return None
```

- [ ] **Step 4: Implement mqtt_bridge.py**

Create `smarthouse-v2/backend/app/mqtt_bridge.py`:

```python
import asyncio
import json
import logging

import aiomqtt

from .topics import BASE, config_topic, parse_device_topic

log = logging.getLogger("mqtt_bridge")


def parse_telemetry(topic: str, payload: bytes):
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
                            await self.on_telemetry(device_id, data)
            except aiomqtt.MqttError as exc:
                log.warning("MQTT bridge disconnected: %s; retrying in 5s", exc)
                self.connected = False
                self._client = None
                await asyncio.sleep(5)

    async def publish_config(self, device_id: str, config: dict):
        if self._client is None:
            raise RuntimeError("MQTT bridge not connected")
        await self._client.publish(
            config_topic(device_id), json.dumps(config), qos=1, retain=True
        )
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_mqtt_bridge.py -v`
Expected: PASS (6 passed).

- [ ] **Step 6: Commit**

```bash
git add smarthouse-v2/backend/app/topics.py smarthouse-v2/backend/app/mqtt_bridge.py smarthouse-v2/backend/tests/test_mqtt_bridge.py
git commit -m "feat(backend): add MQTT topic helpers and reconnecting bridge"
```

---

### Task 5: REST API + FastAPI app

**Files:**
- Create: `smarthouse-v2/backend/app/api.py`
- Create: `smarthouse-v2/backend/app/main.py`
- Create: `smarthouse-v2/backend/tests/conftest.py`
- Create: `smarthouse-v2/backend/tests/test_api.py`

**Interfaces:**
- Consumes: `DeviceConfig` (schemas), `Device`/`Reading` (models), `get_session`/`engine`/`init_db` (db).
- Produces: `api.router` (FastAPI `APIRouter`, prefix `/api`) with: `POST /api/devices {name}` → device; `GET /api/devices` → list; `GET /api/devices/{id}` → device; `PUT /api/devices/{id}/config` (body = config dict) → stored config (validates, publishes retained if bridge connected); `GET /api/devices/{id}/telemetry?limit=N` → readings oldest-first. `main.py` produces `app` (FastAPI), reading `MQTT_DISABLED` env to skip the broker in tests.

- [ ] **Step 1: Write the test fixtures**

Create `smarthouse-v2/backend/tests/conftest.py`:

```python
import os
import pytest

os.environ["MQTT_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///./test_smarthouse.db"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Fresh DB file per test run
    db_file = tmp_path / "t.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    # Import after env is set so the engine binds to the test DB
    import importlib
    import app.db as db
    importlib.reload(db)
    import app.api as api
    importlib.reload(api)
    import app.main as main
    importlib.reload(main)
    from fastapi.testclient import TestClient
    with TestClient(main.app) as c:
        yield c
```

- [ ] **Step 2: Write the failing API tests**

Create `smarthouse-v2/backend/tests/test_api.py`:

```python
def _greenhouse_config(device_id):
    return {
        "device_id": device_id, "name": "Greenhouse 1", "report_interval_s": 10,
        "sensors": [{"id": "soil1", "type": "soil_moisture", "pin": "A0"}],
        "actuators": [{"id": "pump", "type": "relay", "pin": "D1"}],
        "rules": [{"id": "irr", "input": "soil1", "actuator": "pump",
                   "when": "above", "on_threshold": 750, "off_threshold": 700}],
    }

def test_create_and_get_device(client):
    r = client.post("/api/devices", json={"name": "Greenhouse 1"})
    assert r.status_code == 200
    dev = r.json()
    assert dev["name"] == "Greenhouse 1"
    device_id = dev["device_id"]

    r2 = client.get(f"/api/devices/{device_id}")
    assert r2.status_code == 200
    assert r2.json()["device_id"] == device_id

def test_list_devices(client):
    client.post("/api/devices", json={"name": "A"})
    client.post("/api/devices", json={"name": "B"})
    r = client.get("/api/devices")
    assert r.status_code == 200
    assert len(r.json()) == 2

def test_put_valid_config(client):
    device_id = client.post("/api/devices", json={"name": "G"}).json()["device_id"]
    r = client.put(f"/api/devices/{device_id}/config", json=_greenhouse_config(device_id))
    assert r.status_code == 200
    assert r.json()["rules"][0]["id"] == "irr"

def test_put_invalid_config_rejected(client):
    device_id = client.post("/api/devices", json={"name": "G"}).json()["device_id"]
    bad = _greenhouse_config(device_id)
    bad["rules"][0]["actuator"] = "ghost"
    r = client.put(f"/api/devices/{device_id}/config", json=bad)
    assert r.status_code == 422

def test_get_telemetry_empty(client):
    device_id = client.post("/api/devices", json={"name": "G"}).json()["device_id"]
    r = client.get(f"/api/devices/{device_id}/telemetry")
    assert r.status_code == 200
    assert r.json() == []

def test_get_missing_device_404(client):
    assert client.get("/api/devices/nope").status_code == 404
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_api.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.api'`.

- [ ] **Step 4: Implement api.py**

Create `smarthouse-v2/backend/app/api.py`:

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ValidationError
from sqlmodel import Session, select

from .db import get_session
from .models import Device, Reading
from .schemas import DeviceConfig

router = APIRouter(prefix="/api")


class CreateDevice(BaseModel):
    name: str


def _default_config(device_id: str, name: str) -> dict:
    return {
        "device_id": device_id, "name": name, "report_interval_s": 10,
        "sensors": [], "actuators": [], "rules": [],
    }


@router.post("/devices")
def create_device(body: CreateDevice, session: Session = Depends(get_session)):
    device_id = uuid.uuid4().hex
    cfg = _default_config(device_id, body.name)
    dev = Device(device_id=device_id, name=body.name, config=cfg)
    session.add(dev)
    session.commit()
    session.refresh(dev)
    return dev


@router.get("/devices")
def list_devices(session: Session = Depends(get_session)):
    return session.exec(select(Device)).all()


@router.get("/devices/{device_id}")
def get_device(device_id: str, session: Session = Depends(get_session)):
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    return dev


@router.put("/devices/{device_id}/config")
async def update_config(device_id: str, config: dict, request: Request,
                        session: Session = Depends(get_session)):
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    config["device_id"] = device_id  # device_id is owned by the server
    try:
        validated = DeviceConfig.model_validate(config)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())
    dev.config = validated.model_dump()
    session.add(dev)
    session.commit()

    bridge = getattr(request.app.state, "bridge", None)
    if bridge is not None and getattr(bridge, "connected", False):
        await bridge.publish_config(device_id, dev.config)
    return dev.config


@router.get("/devices/{device_id}/telemetry")
def get_telemetry(device_id: str, limit: int = 100, session: Session = Depends(get_session)):
    rows = session.exec(
        select(Reading).where(Reading.device_id == device_id)
        .order_by(Reading.id.desc()).limit(limit)
    ).all()
    return list(reversed(rows))
```

- [ ] **Step 5: Implement main.py**

Create `smarthouse-v2/backend/app/main.py`:

```python
import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from .api import router
from .db import engine, init_db
from .models import Reading
from .mqtt_bridge import MqttBridge


async def _store_telemetry(device_id: str, payload: dict):
    with Session(engine) as session:
        session.add(Reading(device_id=device_id, payload=payload))
        session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if os.getenv("MQTT_DISABLED") == "1":
        app.state.bridge = None
        yield
        return
    host = os.getenv("MQTT_BROKER_HOST", "test.mosquitto.org")
    port = int(os.getenv("MQTT_BROKER_PORT", "1883"))
    bridge = MqttBridge(host, port, _store_telemetry)
    app.state.bridge = bridge
    task = asyncio.create_task(bridge.run())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="smarthouse-v2", lifespan=lifespan)
app.include_router(router)

# Static dashboard (created in Task 6). html=True serves index.html at "/".
_web_dir = os.path.join(os.path.dirname(__file__), "..", "..", "web")
if os.path.isdir(_web_dir):
    app.mount("/", StaticFiles(directory=_web_dir, html=True), name="web")
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_api.py -v`
Expected: PASS (6 passed).

- [ ] **Step 7: Run the full suite**

Run: `cd smarthouse-v2/backend && python -m pytest -v`
Expected: PASS (all tasks 1–5 green).

- [ ] **Step 8: Commit**

```bash
git add smarthouse-v2/backend/app/api.py smarthouse-v2/backend/app/main.py smarthouse-v2/backend/tests/conftest.py smarthouse-v2/backend/tests/test_api.py
git commit -m "feat(backend): add REST API and FastAPI app with MQTT lifespan"
```

---

### Task 6: Static web dashboard

**Files:**
- Create: `smarthouse-v2/web/index.html`
- Create: `smarthouse-v2/web/app.js`
- Create: `smarthouse-v2/web/style.css`

**Interfaces:**
- Consumes: the REST API from Task 5 (`/api/devices`, `/api/devices/{id}`, `/api/devices/{id}/config`, `/api/devices/{id}/telemetry`).
- Produces: a single-page dashboard — device list + create, a JSON config editor with save, and a telemetry table that polls every 3s. No build step, no external libraries.

This task is verified manually (Step 4) because it is static UI over the already-tested API.

- [ ] **Step 1: Create index.html**

Create `smarthouse-v2/web/index.html`:

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>smarthouse-v2</title>
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <header><h1>smarthouse-v2</h1></header>
  <main>
    <section id="devices">
      <h2>Devices</h2>
      <ul id="device-list"></ul>
      <form id="create-form">
        <input id="device-name" placeholder="New device name" required />
        <button type="submit">Add device</button>
      </form>
    </section>
    <section id="detail" hidden>
      <h2 id="detail-title"></h2>
      <p>Status: <span id="status-badge">—</span></p>
      <h3>Config</h3>
      <textarea id="config-editor" rows="18" spellcheck="false"></textarea>
      <div>
        <button id="save-config">Save &amp; push config</button>
        <span id="save-msg"></span>
      </div>
      <h3>Latest telemetry</h3>
      <table id="telemetry"><thead><tr><th>time</th><th>readings</th><th>actuators</th></tr></thead>
        <tbody></tbody></table>
    </section>
  </main>
  <script src="app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Create app.js**

Create `smarthouse-v2/web/app.js`:

```javascript
let selectedId = null;
let pollTimer = null;

async function api(path, opts) {
  const res = await fetch("/api" + path, opts);
  if (!res.ok) throw new Error((await res.text()) || res.status);
  return res.status === 204 ? null : res.json();
}

async function loadDevices() {
  const devices = await api("/devices");
  const ul = document.getElementById("device-list");
  ul.innerHTML = "";
  devices.forEach((d) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.textContent = d.name + "  (" + d.device_id.slice(0, 8) + ")";
    btn.onclick = () => selectDevice(d.device_id);
    li.appendChild(btn);
    ul.appendChild(li);
  });
}

async function selectDevice(id) {
  selectedId = id;
  const dev = await api("/devices/" + id);
  document.getElementById("detail").hidden = false;
  document.getElementById("detail-title").textContent = dev.name;
  document.getElementById("config-editor").value = JSON.stringify(dev.config, null, 2);
  document.getElementById("save-msg").textContent = "";
  if (pollTimer) clearInterval(pollTimer);
  refreshTelemetry();
  pollTimer = setInterval(refreshTelemetry, 3000);
}

async function refreshTelemetry() {
  if (!selectedId) return;
  const rows = await api("/devices/" + selectedId + "/telemetry?limit=20");
  const tbody = document.querySelector("#telemetry tbody");
  tbody.innerHTML = "";
  rows.slice().reverse().forEach((r) => {
    const tr = document.createElement("tr");
    tr.innerHTML =
      "<td>" + (r.ts || "") + "</td>" +
      "<td>" + JSON.stringify(r.payload.readings || {}) + "</td>" +
      "<td>" + JSON.stringify(r.payload.actuators || {}) + "</td>";
    tbody.appendChild(tr);
  });
}

document.getElementById("create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("device-name").value;
  await api("/devices", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  document.getElementById("device-name").value = "";
  loadDevices();
});

document.getElementById("save-config").addEventListener("click", async () => {
  const msg = document.getElementById("save-msg");
  try {
    const cfg = JSON.parse(document.getElementById("config-editor").value);
    await api("/devices/" + selectedId + "/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cfg),
    });
    msg.textContent = "Saved + pushed.";
  } catch (err) {
    msg.textContent = "Error: " + err.message;
  }
});

loadDevices();
```

- [ ] **Step 3: Create style.css**

Create `smarthouse-v2/web/style.css`:

```css
* { box-sizing: border-box; }
body { font-family: system-ui, sans-serif; margin: 0; color: #1a2b1a; background: #f4f7f4; }
header { background: #2e7d32; color: #fff; padding: 12px 20px; }
header h1 { margin: 0; font-size: 20px; }
main { display: flex; gap: 24px; padding: 20px; flex-wrap: wrap; }
section { background: #fff; border: 1px solid #d7e0d7; border-radius: 8px; padding: 16px; }
#devices { min-width: 240px; }
#detail { flex: 1; min-width: 320px; }
#device-list { list-style: none; padding: 0; }
#device-list button { width: 100%; text-align: left; padding: 8px; margin: 2px 0; cursor: pointer; }
textarea { width: 100%; font-family: ui-monospace, monospace; font-size: 13px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { border: 1px solid #d7e0d7; padding: 6px; text-align: left; vertical-align: top; }
button { background: #2e7d32; color: #fff; border: 0; border-radius: 4px; padding: 8px 12px; cursor: pointer; }
#save-msg { margin-left: 10px; font-size: 13px; }
```

- [ ] **Step 4: Manual verification**

Run the server and click through the UI:

```bash
cd smarthouse-v2/backend && MQTT_DISABLED=1 python -m uvicorn app.main:app --reload
```
Open `http://localhost:8000`. Expected: add a device → it appears in the list → click it → the JSON config editor shows the default config → edit + Save shows "Saved + pushed." → telemetry table is empty (no device reporting yet). Stop the server.

- [ ] **Step 5: Commit**

```bash
git add smarthouse-v2/web/index.html smarthouse-v2/web/app.js smarthouse-v2/web/style.css
git commit -m "feat(web): add static dashboard (device list, config editor, telemetry)"
```

---

### Task 7: Virtual device simulator

**Files:**
- Create: `smarthouse-v2/sim/virtual_device.py`
- Create: `smarthouse-v2/sim/README.md`
- Create: `smarthouse-v2/backend/tests/test_sim_logic.py`

**Interfaces:**
- Consumes: `DeviceConfig` (schemas), `evaluate` (rules), topic helpers (topics) — imported from the backend package. The simulator reuses the backend rule engine to prove the shared-brain design.
- Produces: `fake_readings(config, prev_readings) -> dict[str, float]` (pure, deterministic given a seeded RNG) and a runnable `virtual_device.py` that subscribes to a device's config and publishes telemetry each interval.

- [ ] **Step 1: Write the failing test for the pure helper**

Create `smarthouse-v2/backend/tests/test_sim_logic.py`:

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sim"))

from app.schemas import DeviceConfig
from virtual_device import fake_readings

def _cfg():
    return DeviceConfig.model_validate({
        "device_id": "d", "name": "t",
        "sensors": [
            {"id": "soil1", "type": "soil_moisture", "pin": "A0"},
            {"id": "dht1", "type": "dht", "pin": "D4", "metrics": ["temp", "humidity"]},
        ],
        "actuators": [{"id": "pump", "type": "relay", "pin": "D1"}],
        "rules": [],
    })

def test_fake_readings_covers_all_reading_keys():
    cfg = _cfg()
    readings = fake_readings(cfg, {})
    assert set(readings.keys()) == cfg.reading_keys()

def test_fake_readings_are_numeric_and_bounded():
    cfg = _cfg()
    r = fake_readings(cfg, {})
    assert 0 <= r["soil1"] <= 1023          # ESP8266 ADC range
    assert -20 <= r["dht1.temp"] <= 60
    assert 0 <= r["dht1.humidity"] <= 100
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_sim_logic.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'virtual_device'`.

- [ ] **Step 3: Implement virtual_device.py**

Create `smarthouse-v2/sim/virtual_device.py`:

```python
"""Virtual smarthouse-v2 device. Subscribes to its config over MQTT and
publishes telemetry obeying the shared rule engine. No hardware required.

Usage:
  PYTHONPATH=../backend python virtual_device.py <device_id> \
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
from app.schemas import DeviceConfig          # noqa: E402
from app.rules import evaluate                # noqa: E402
from app.topics import config_topic, telemetry_topic, status_topic  # noqa: E402

import aiomqtt  # noqa: E402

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

    async with aiomqtt.Client(
        host, port,
        will=aiomqtt.Will(status_topic(device_id), b"offline", qos=1, retain=True),
    ) as client:
        await client.publish(status_topic(device_id), b"online", qos=1, retain=True)
        await client.subscribe(config_topic(device_id))
        print(f"virtual device {device_id} online; waiting for config…")

        async def loop():
            nonlocal readings, state
            while True:
                if config is not None:
                    readings = fake_readings(config, readings)
                    state = evaluate(config, readings, state)
                    payload = {"readings": readings, "actuators": state}
                    await client.publish(telemetry_topic(device_id), json.dumps(payload))
                    print("published", payload)
                await asyncio.sleep(config.report_interval_s if config else 5)

        task = asyncio.create_task(loop())
        async for message in client.messages:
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd smarthouse-v2/backend && python -m pytest tests/test_sim_logic.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Create the sim README**

Create `smarthouse-v2/sim/README.md`:

```markdown
# Virtual device

Simulates a smarthouse-v2 device with no hardware, reusing the backend rule engine.

## End-to-end smoke test (needs network: public MQTT broker)

1. Start the backend pointed at the public broker:
   `cd ../backend && MQTT_BROKER_HOST=test.mosquitto.org python -m uvicorn app.main:app`
2. In the web UI (http://localhost:8000) create a device and copy its `device_id`.
3. Give it a config with at least one sensor + actuator + rule and Save.
4. Run the simulator:
   `cd ../sim && python virtual_device.py <device_id>`
5. Watch the dashboard telemetry table fill in, and the actuator states flip
   as the simulated readings cross the rule thresholds.
```

- [ ] **Step 6: Commit**

```bash
git add smarthouse-v2/sim/virtual_device.py smarthouse-v2/sim/README.md smarthouse-v2/backend/tests/test_sim_logic.py
git commit -m "feat(sim): add virtual device reusing shared rule engine"
```

---

### Task 8: Dev tooling, env, and top-level README

**Files:**
- Create: `smarthouse-v2/backend/.env.example`
- Create: `smarthouse-v2/docker-compose.yml`
- Create: `smarthouse-v2/.gitignore`
- Create: `smarthouse-v2/README.md`

**Interfaces:**
- Consumes: all prior tasks.
- Produces: runnable dev tooling and documentation. No unit tests (config/docs); verified by running the documented commands.

- [ ] **Step 1: Create .env.example**

Create `smarthouse-v2/backend/.env.example`:

```
# MQTT broker (public test broker by default — swap to a private broker before production)
MQTT_BROKER_HOST=test.mosquitto.org
MQTT_BROKER_PORT=1883
# Set to 1 to run the API without connecting to a broker (used by tests)
MQTT_DISABLED=0
# SQLite database location
DATABASE_URL=sqlite:///./smarthouse.db
```

- [ ] **Step 2: Create .gitignore**

Create `smarthouse-v2/.gitignore`:

```
__pycache__/
*.pyc
*.db
.env
.venv/
```

- [ ] **Step 3: Create docker-compose.yml**

Create `smarthouse-v2/docker-compose.yml`:

```yaml
# Dev convenience: runs the backend. Uses the public MQTT test broker by default.
# (A local Mosquitto service can be added here when moving off the public broker.)
services:
  backend:
    image: python:3.11-slim
    working_dir: /app/backend
    volumes:
      - ./:/app
    command: bash -c "pip install -r requirements.txt && uvicorn app.main:app --host 0.0.0.0 --port 8000"
    environment:
      MQTT_BROKER_HOST: ${MQTT_BROKER_HOST:-test.mosquitto.org}
      MQTT_BROKER_PORT: ${MQTT_BROKER_PORT:-1883}
      DATABASE_URL: sqlite:////app/backend/smarthouse.db
    ports:
      - "8000:8000"
```

- [ ] **Step 4: Create top-level README**

Create `smarthouse-v2/README.md`:

```markdown
# smarthouse-v2

Config-driven micro-climate & irrigation controller platform. Modernizes the
2017 `smarthouse` project: behavior is defined by a per-device JSON config
(sensors, actuators, rules) instead of being hardcoded.

## Components
- `backend/` — FastAPI: config store + validator, MQTT bridge, REST API, serves the dashboard.
- `web/` — static dashboard (device list, config editor, telemetry).
- `sim/` — virtual device for end-to-end testing without hardware.
- `firmware/` — ESP8266 Arduino sketch (separate follow-up plan).

## Quick start
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m pytest                 # run the test suite
uvicorn app.main:app --reload    # serve API + dashboard at http://localhost:8000
```

Then create a device in the UI and run the simulator (see `sim/README.md`).

## Configuration model
Config is **cloud-managed**: edit it in the dashboard; the backend validates it
and pushes it (retained) over MQTT to the device. One generic rule primitive —
"compare a sensor metric to threshold(s) and drive a relay, with hysteresis" —
covers irrigation, climate, and ventilation use cases.

MQTT topics: `smarthouse/v2/<device_id>/{config,telemetry,status}`.

## Status / known gaps (v1)
- No auth — local/single-user only. Add before any multi-user deployment.
- Public dev broker (topics are world-readable). Swap to a private broker + TLS before production.
- ESP8266 firmware is a follow-up plan; the simulator stands in for hardware today.
```

- [ ] **Step 5: Verify the full suite once more**

Run: `cd smarthouse-v2/backend && python -m pytest -v`
Expected: PASS (all tests from Tasks 1–7 green).

- [ ] **Step 6: Commit**

```bash
git add smarthouse-v2/backend/.env.example smarthouse-v2/docker-compose.yml smarthouse-v2/.gitignore smarthouse-v2/README.md
git commit -m "chore: add dev tooling, env example, and project README"
```

---

## Plan self-review

- **Spec coverage:** §2 product vision → README + schema (T1); §3 config model (cloud-managed push) → T5 `update_config` publishes retained (T4); §4 architecture → T4/T5/T6/T7; §5 topics → T4 `topics.py`; §6 config schema + single rule primitive + hysteresis → T1 schema + T2 engine; §7 data flow → T5 + T7 round trip; §8 fail-safe (idle/OFF on bad config) → T2 (unruled/missing default off) + T7 sim keeps last good config; §9 layout → all tasks; §10 testing (pure-function engine, TestClient, sim e2e) → T2/T5/T7; §11 scope (soil+dht sensors, relay, retained config, LWT) → T1/T4/T7; §12 constraints (env broker, RAM note, no-auth) → Global Constraints + README. Firmware (§9 `firmware/`) is intentionally deferred to Plan 2 — noted in README and the plan intro.
- **Placeholder scan:** none — every code step has complete code; no TBD/TODO.
- **Type consistency:** `evaluate(config, readings, prev_state) -> dict[str,bool]` used identically in T2 tests, T7 sim. `DeviceConfig.reading_keys()` used in T1, T2, T7. Topic helpers `config_topic/telemetry_topic/status_topic` consistent across T4/T7. `MqttBridge(host, port, on_telemetry)` + `.connected` + `publish_config` consistent across T4/T5. API paths consistent across T5/T6.

## Deferred to Plan 2 (firmware)
ESP8266 Arduino sketch under `smarthouse-v2/firmware/` (PlatformIO): WiFi + MQTT connect, subscribe retained config, parse with ArduinoJson (bounded doc size for RAM), mirror the `evaluate` rule logic (shared test vectors with Task 2), drive relays, publish telemetry, LWT online/offline, reconnect with backoff. Written after this platform plan is validated end-to-end with the simulator.
