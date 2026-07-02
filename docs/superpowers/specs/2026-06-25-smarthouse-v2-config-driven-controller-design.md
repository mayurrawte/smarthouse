# smarthouse-v2 — Config-Driven Micro-Climate & Irrigation Controller

**Date:** 2026-06-25
**Status:** Approved design (pre-implementation)
**Supersedes:** The 2017 `smarthouse` project (NodeMCU/Lua firmware + Django 1.11 / Python 2 backend, MQTT to the now-decommissioned `iot.eclipse.org`).

## 1. Background & motivation

The original 2017 project is conceptually still relevant — sense soil moisture + air temp/humidity, then drive a water pump / fan / heater over MQTT — but its implementation is dead:

- Python 2 and Django 1.11 (both EOL).
- MQTT broker `iot.eclipse.org` decommissioned.
- NodeMCU/Lua firmware with **hardcoded** pins (`gpio 6/7/1`), thresholds (`moisture > 750`, `humi > 40`), and topics.
- Several bugs (`m:close()` right after connect; `data['moist'] = moist` referencing an undefined var) and security issues (hardcoded secret key, `DEBUG=True`, one shared password for all users).

`smarthouse-v2` is a clean rebuild in a new folder (`smarthouse-v2/`) that keeps the original architecture (device → MQTT → backend → dashboard) but modernizes the stack and, crucially, makes behavior **configuration-driven** instead of hardcoded.

## 2. Product vision

A **generic, configuration-driven micro-climate + irrigation controller platform**. One firmware build and one backend; each device's behavior is defined entirely by a per-device JSON config stored in the cloud and pushed to the device. The *same* product becomes:

- a **greenhouse / grow-tent controller** (temp + humidity + moisture → fan, heater, pump),
- a **self-watering plant monitor** (moisture → pump),
- a **mushroom fruiting chamber** (humidity + fresh-air-exchange fan),

…purely by changing configuration. No firmware or backend code changes per use case.

## 3. Locked technical decisions

| Decision | Choice | Notes |
|---|---|---|
| Config model | **Cloud-managed, pushed to device** | Backend is the brain; device is a thin executor. User edits config in the UI; backend publishes it (retained) over MQTT. No reflashing to reconfigure. |
| Device hardware/firmware | **ESP8266 + Arduino C++** | Keeps the cheap original hardware. Moves off NodeMCU/Lua. RAM-constrained (~40–50 KB heap) → config schema and rule engine kept lean. |
| Backend | **FastAPI + Python 3** | Config store + validator, MQTT bridge, REST/WS API, serves static UI. |
| Storage | **SQLite** | Faithful to original `db.sqlite3`; via SQLModel/SQLAlchemy. |
| MQTT broker | **Public test broker (dev only)** | e.g. `test.mosquitto.org` / `broker.hivemq.com`. Endpoint is an env var so it can be swapped for a private broker before any real deployment. |
| Web UI | **Static HTML + vanilla JS** | Device list, config editor, telemetry + history chart. No build step. |

## 4. Architecture

```
[ESP8266 device] --MQTT--> [public broker] <--MQTT-- [FastAPI backend] <--HTTP/JSON-- [static web UI]
   thin executor                                       brain + store + bridge
```

- **Device:** subscribes to its retained config topic, parses it, runs `sense → evaluate rules → actuate` on a timer, publishes telemetry. Nothing hardcoded.
- **Backend:** validates and stores configs; MQTT bridge ingests telemetry into SQLite and publishes config (retained); REST API for device/config/telemetry CRUD; serves the static UI.
- **Web UI:** add/list devices, edit config (form + raw JSON), view live state + history.
- **Broker:** env-configurable; public test broker in dev.

## 5. MQTT topic design (per device)

| Topic | Direction | Retained | Payload |
|---|---|---|---|
| `smarthouse/v2/<device_id>/config` | backend → device | yes | full config JSON |
| `smarthouse/v2/<device_id>/telemetry` | device → backend | no | sensor readings + actuator states |
| `smarthouse/v2/<device_id>/status` | device → backend (LWT) | yes | `"online"` / `"offline"` |

Retained config means a device that boots later still receives its config. LWT drives the online/offline badge in the UI.

## 6. Configuration schema (the core of "generic")

A config declares **sensors**, **actuators**, and **rules**:

```json
{
  "device_id": "uuid",
  "name": "Greenhouse 1",
  "report_interval_s": 10,
  "sensors": [
    { "id": "soil1", "type": "soil_moisture", "pin": "A0" },
    { "id": "dht1",  "type": "dht", "pin": "D4", "metrics": ["temp", "humidity"] }
  ],
  "actuators": [
    { "id": "pump", "type": "relay", "pin": "D1", "active_high": true },
    { "id": "fan",  "type": "relay", "pin": "D2", "active_high": true }
  ],
  "rules": [
    { "id": "irrigate", "input": "soil1", "actuator": "pump",
      "when": "above", "on_threshold": 750, "off_threshold": 700 }
  ]
}
```

### The single rule primitive

There is exactly **one** rule type: *compare a sensor metric to threshold(s) and drive a relay, with hysteresis.*

- `input`: a sensor id, or `sensor.metric` (e.g. `dht1.humidity`).
- `when`: `below` | `above` | `between`.
- `on_threshold` / `off_threshold`: separate thresholds provide **hysteresis** so the relay does not chatter near the boundary. (`between` uses a low/high pair.)
- `actuator`: the relay id to drive.

This one primitive reproduces every behavior in the 2017 code:
- `moisture > 750 → pump` → one `above` rule.
- humidity bands (`heater if <20`, `fan if >40`, off between) → a `below` rule on the heater + an `above` rule on the fan.

It deliberately is **not** a scripting/expression language (YAGNI). Hysteresis is a concrete improvement over the original's naive `>`/`<` comparisons, which would toggle relays rapidly at the threshold.

### Validation

The config schema is defined once as a pydantic model in the backend and is the single source of truth. Configs are validated before being published. Rule `input`/`actuator` references must resolve to declared sensors/actuators.

## 7. Data flow

1. User adds a device in the UI → backend mints a `device_id`, stores an initial config.
2. User edits config → backend validates → publishes **retained** config to `.../config`.
3. Device boots → connects WiFi + MQTT → receives retained config → builds sensor/actuator/rule objects.
4. Every `report_interval_s`: read sensors → evaluate rules (tracking per-rule hysteresis state) → set relays → publish telemetry (readings + actuator states).
5. Backend bridge stores telemetry in SQLite.
6. UI shows current state + history chart; LWT status drives the online/offline badge.

## 8. Error handling & fail-safe

- **Device:** WiFi/MQTT reconnect with backoff; if no valid config has been received, **stay idle and keep all actuators OFF**; on malformed config, keep the last good config; on config error with no prior good config, all actuators OFF. Watchdog to recover from hangs.
- **Backend:** reject invalid configs (schema + reference checks) before publishing; tolerate broker disconnects with reconnect; log (don't crash on) malformed telemetry.

## 9. Project layout

```
smarthouse-v2/
  firmware/            ESP8266 Arduino sketch (PlatformIO)
    platformio.ini
    src/main.cpp       WiFi + MQTT loop
    src/config.*       config parse/build
    src/rules.*        rule engine + hysteresis
  backend/
    app/
      main.py          FastAPI app + static serving
      api.py           REST routes (device/config/telemetry CRUD)
      mqtt_bridge.py   async MQTT client: ingest telemetry, publish config
      models.py        SQLModel: Device, Config, Reading
      schemas.py       pydantic config schema (single source of truth)
      db.py
    requirements.txt
    .env.example       broker host/port, db url
  web/                 static dashboard
    index.html
    app.js
    style.css
  sim/
    virtual_device.py  fake device: obeys config over MQTT, emits fake telemetry
  docker-compose.yml
  README.md
```

## 10. Testing strategy

- **Rule engine as a pure function:** `evaluate(config, readings, prev_state) → actuator_states`. Unit-tested table-driven, using the exact 2017 thresholds as cases. This is the TDD core and is mirrored between backend (reference) and firmware.
- **Backend:** pytest + FastAPI `TestClient` for the REST API; config-schema validation tests (valid + invalid + dangling references).
- **MQTT bridge:** tested against a local broker (or mock) — config publish → device echo → telemetry ingest.
- **End-to-end:** the `sim/` virtual device verifies config-push → telemetry round-trip with no physical board.
- **Firmware:** rule logic shares test vectors with the backend reference; real-device smoke test.

## 11. v1 scope (YAGNI)

**In scope:**
- Device CRUD + config editor (form + raw JSON), with schema validation.
- The single rule primitive: `below` / `above` / `between` with hysteresis.
- Sensor types: `soil_moisture` (ADC), `dht` (temp + humidity). Actuator type: `relay`.
- Telemetry ingest + SQLite storage + dashboard (current state + simple history chart).
- Retained config push + LWT online/offline.
- Virtual device simulator (`sim/`).
- ESP8266 firmware sketch.

**Deferred (known gaps, explicitly out of v1):**
- User auth / multi-tenant. The 2017 auth was broken (shared password). v1 is **single-user / local-only**; auth is a known gap to add before any multi-user deployment.
- TLS + per-device broker auth (deferred while using a public dev broker; required before production).
- OTA firmware updates.
- Time/schedule-based rules; alerts/notifications; sensor calibration UI.
- Rule chaining / scripting language.

## 12. Known constraints & risks

- **ESP8266 RAM:** JSON config + (eventually) TLS MQTT is tight. Keep configs small; prefer `ArduinoJson` with bounded document sizes; cap sensor/actuator/rule counts in v1.
- **Public broker:** anyone can read/write the topics. Acceptable for dev only; the design isolates the broker behind an env var precisely so it can be swapped. Do not put private data on the dev broker.
- **No auth in v1:** the backend and dashboard are for trusted/local use until auth lands.
