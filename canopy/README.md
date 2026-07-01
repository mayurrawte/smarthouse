# Canopy

Config-driven micro-climate & irrigation controller platform. Modernizes the
2017 `smarthouse` project: behavior is defined by a per-device JSON config
(sensors, actuators, rules) instead of being hardcoded.

## Components
- `backend/` — FastAPI: config store + validator, MQTT bridge, REST API, serves the dashboard.
- `web/` — static dashboard (devices, presets, config editor, manual override, telemetry chart).
- `sim/` — virtual device for end-to-end testing without hardware.
- `firmware/` — ESP8266 Arduino sketch (separate follow-up plan).

## Features
- **Config-driven control** — one generic rule primitive ("compare a sensor metric
  to threshold(s) and drive a relay, with hysteresis") covers irrigation, climate,
  and ventilation.
- **Presets** — one click turns a device into a Greenhouse, Plant Waterer, or
  Mushroom Chamber (`GET /api/presets`).
- **Manual override** — force any relay `on`/`off`, or `auto` to release it back to
  the rules; the override map is pushed (retained) so it survives device reconnects.
- **Live status** — device online/offline via MQTT LWT, shown in the dashboard.
- **Telemetry** — stored history, a table, and a per-metric line chart.
- **Device management** — create, rename, and delete devices.

## Quick start
```bash
uv sync                                 # create .venv + install deps (from uv.lock)
cp backend/.env.example backend/.env
cd backend && uv run uvicorn app.main:app --reload   # API + dashboard at http://localhost:8000
```

Then create a device in the UI, apply a preset, and run the simulator
(see `sim/README.md`).

## Configuration model
Config is **cloud-managed**: edit it in the dashboard; the backend validates it
and pushes it (retained) over MQTT to the device.

MQTT topics (per device): `canopy/<device_id>/{config,telemetry,status,cmd}`
— `config` and `cmd` flow backend→device (retained); `telemetry` and `status`
(LWT) flow device→backend.

## REST API (selected)
- `GET/POST /api/devices`, `GET/PATCH/DELETE /api/devices/{id}`
- `PUT /api/devices/{id}/config` — validate + push config
- `GET /api/devices/{id}/telemetry?limit=N` — readings (oldest-first)
- `GET /api/devices/{id}/status` — online/offline/unknown
- `GET/POST /api/devices/{id}/command` — read / set manual overrides
- `GET /api/presets` — starter configs

## Status / known gaps (v1)
- No automated tests in this revision (removed by request — recoverable from git history).
- No auth — local/single-user only. Add before any multi-user deployment.
- Public dev broker (topics are world-readable). Swap to a private broker + TLS before production.
- ESP8266 firmware is a follow-up plan; the simulator stands in for hardware today.
