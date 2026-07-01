"""Starter config presets — the same platform configured into different products.

Each preset is a complete, schema-valid DeviceConfig (with an empty device_id
placeholder that the API fills in when the preset is saved to a real device).
"""

PRESETS = [
    {
        "key": "greenhouse",
        "name": "Greenhouse",
        "description": "Soil moisture + air climate: irrigate, cool, and heat.",
        "config": {
            "device_id": "",
            "name": "Greenhouse",
            "report_interval_s": 10,
            "sensors": [
                {"id": "soil1", "type": "soil_moisture", "pin": "A0"},
                {"id": "dht1", "type": "dht", "pin": "D4", "metrics": ["temp", "humidity"]},
            ],
            "actuators": [
                {"id": "pump", "type": "relay", "pin": "D1", "active_high": True},
                {"id": "fan", "type": "relay", "pin": "D2", "active_high": True},
                {"id": "heater", "type": "relay", "pin": "D3", "active_high": True},
            ],
            "rules": [
                {
                    "id": "irrigate",
                    "input": "soil1",
                    "actuator": "pump",
                    "when": "above",
                    "on_threshold": 750,
                    "off_threshold": 700,
                },
                {
                    "id": "cool",
                    "input": "dht1.temp",
                    "actuator": "fan",
                    "when": "above",
                    "on_threshold": 30,
                    "off_threshold": 27,
                },
                {
                    "id": "heat",
                    "input": "dht1.temp",
                    "actuator": "heater",
                    "when": "below",
                    "on_threshold": 16,
                    "off_threshold": 19,
                },
            ],
        },
    },
    {
        "key": "plant_waterer",
        "name": "Plant Waterer",
        "description": "Self-watering single plant: soil moisture drives the pump.",
        "config": {
            "device_id": "",
            "name": "Plant Waterer",
            "report_interval_s": 30,
            "sensors": [{"id": "soil1", "type": "soil_moisture", "pin": "A0"}],
            "actuators": [{"id": "pump", "type": "relay", "pin": "D1", "active_high": True}],
            "rules": [
                {
                    "id": "irrigate",
                    "input": "soil1",
                    "actuator": "pump",
                    "when": "above",
                    "on_threshold": 800,
                    "off_threshold": 720,
                },
            ],
        },
    },
    {
        "key": "mushroom",
        "name": "Mushroom Chamber",
        "description": "Fruiting chamber: humidity mister + fresh-air-exchange fan.",
        "config": {
            "device_id": "",
            "name": "Mushroom Chamber",
            "report_interval_s": 15,
            "sensors": [
                {"id": "dht1", "type": "dht", "pin": "D4", "metrics": ["temp", "humidity"]}
            ],
            "actuators": [
                {"id": "mister", "type": "relay", "pin": "D1", "active_high": True},
                {"id": "fan", "type": "relay", "pin": "D2", "active_high": True},
            ],
            "rules": [
                {
                    "id": "humidify",
                    "input": "dht1.humidity",
                    "actuator": "mister",
                    "when": "below",
                    "on_threshold": 85,
                    "off_threshold": 92,
                },
                {
                    "id": "fresh_air",
                    "input": "dht1.temp",
                    "actuator": "fan",
                    "when": "above",
                    "on_threshold": 24,
                    "off_threshold": 21,
                },
            ],
        },
    },
]
