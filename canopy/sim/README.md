# Virtual device

Simulates a Canopy device with no hardware, reusing the backend rule engine.

## End-to-end smoke test (needs network: public MQTT broker)

1. Start the backend pointed at the public broker:
   `cd ../backend && MQTT_BROKER_HOST=test.mosquitto.org uv run uvicorn app.main:app`
2. In the web UI (http://localhost:8000) create a device and copy its `device_id`.
3. Give it a config with at least one sensor + actuator + rule and Save.
4. Run the simulator (from the backend project so the shared venv + `app` package resolve):
   `cd ../backend && uv run python ../sim/virtual_device.py <device_id>`
5. Watch the dashboard telemetry table fill in, and the actuator states flip
   as the simulated readings cross the rule thresholds.
