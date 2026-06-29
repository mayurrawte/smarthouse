BASE = "smarthouse/v2"


def config_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/config"


def telemetry_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/telemetry"


def status_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/status"


def cmd_topic(device_id: str) -> str:
    return f"{BASE}/{device_id}/cmd"


def parse_device_topic(topic: str) -> str | None:
    parts = topic.split("/")
    if len(parts) >= 4 and parts[0] == "smarthouse" and parts[1] == "v2":
        return parts[2]
    return None
