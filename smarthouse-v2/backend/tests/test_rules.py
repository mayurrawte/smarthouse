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

def test_above_turns_on_at_on_threshold_boundary():
    c = cfg([IRRIGATE])
    assert evaluate(c, {"soil1": 750}, {})["pump"] is True

def test_above_turns_off_at_off_threshold_boundary():
    c = cfg([IRRIGATE])
    assert evaluate(c, {"soil1": 700}, {"pump": True})["pump"] is False

def test_below_turns_on_at_on_threshold_boundary():
    rule = {"id": "heat", "input": "dht1.temp", "actuator": "heater",
            "when": "below", "on_threshold": 18, "off_threshold": 21}
    c = cfg([rule])
    assert evaluate(c, {"dht1.temp": 18}, {})["heater"] is True

def test_below_turns_off_at_off_threshold_boundary():
    rule = {"id": "heat", "input": "dht1.temp", "actuator": "heater",
            "when": "below", "on_threshold": 18, "off_threshold": 21}
    c = cfg([rule])
    assert evaluate(c, {"dht1.temp": 21}, {"heater": True})["heater"] is False
