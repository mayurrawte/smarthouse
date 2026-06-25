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
