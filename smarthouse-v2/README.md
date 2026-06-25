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
