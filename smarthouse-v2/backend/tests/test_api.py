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
    body = r.json()
    assert isinstance(body["detail"], list)
    assert "msg" in body["detail"][0]  # structured: has msg field

def test_get_telemetry_empty(client):
    device_id = client.post("/api/devices", json={"name": "G"}).json()["device_id"]
    r = client.get(f"/api/devices/{device_id}/telemetry")
    assert r.status_code == 200
    assert r.json() == []

def test_get_missing_device_404(client):
    assert client.get("/api/devices/nope").status_code == 404

def test_put_config_missing_device_404(client):
    cfg = _greenhouse_config("nonexistent")
    r = client.put("/api/devices/nonexistent/config", json=cfg)
    assert r.status_code == 404

def test_get_status_unknown_by_default(client):
    device_id = client.post("/api/devices", json={"name": "G"}).json()["device_id"]
    r = client.get(f"/api/devices/{device_id}/status")
    assert r.status_code == 200
    assert r.json()["status"] == "unknown"

def test_get_status_reflects_state(client):
    device_id = client.post("/api/devices", json={"name": "G"}).json()["device_id"]
    client.app.state.device_status[device_id] = "online"
    r = client.get(f"/api/devices/{device_id}/status")
    assert r.json()["status"] == "online"
