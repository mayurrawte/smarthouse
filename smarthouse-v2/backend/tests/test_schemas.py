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

def test_above_missing_thresholds_rejected():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "soil1", "actuator": "pump", "when": "above"}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)

def test_between_missing_low_high_rejected():
    bad = {**VALID, "rules": [
        {"id": "x", "input": "dht1.temp", "actuator": "pump", "when": "between"}]}
    with pytest.raises(ValidationError):
        DeviceConfig.model_validate(bad)
