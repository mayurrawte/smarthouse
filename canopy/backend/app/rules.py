from .schemas import DeviceConfig


def evaluate(
    config: DeviceConfig, readings: dict[str, float], prev_state: dict[str, bool]
) -> dict[str, bool]:
    """Pure function. Returns {actuator_id: bool} for every declared actuator.

    - above:  on when value >= on_threshold, off when value <= off_threshold,
              else hold previous (hysteresis).
    - below:  on when value <= on_threshold, off when value >= off_threshold,
              else hold previous (hysteresis).
    - between: on when low <= value <= high, off otherwise.
    Missing readings hold the previous state. Unruled actuators default off.
    """
    result = {a.id: bool(prev_state.get(a.id, False)) for a in config.actuators}

    for rule in config.rules:
        value = readings.get(rule.input)
        if value is None:
            continue  # hold previous
        current = result.get(rule.actuator, False)
        if rule.when == "above":
            if value >= rule.on_threshold:
                current = True
            elif value <= rule.off_threshold:
                current = False
        elif rule.when == "below":
            if value <= rule.on_threshold:
                current = True
            elif value >= rule.off_threshold:
                current = False
        else:  # between
            current = rule.low <= value <= rule.high
        result[rule.actuator] = current

    return result
