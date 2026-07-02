from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SensorCfg(BaseModel):
    id: str
    type: Literal["soil_moisture", "dht"]
    pin: str
    metrics: list[str] | None = None


class ActuatorCfg(BaseModel):
    id: str
    type: Literal["relay"]
    pin: str
    active_high: bool = True


class RuleCfg(BaseModel):
    id: str
    input: str
    actuator: str
    when: Literal["above", "below", "between"]
    on_threshold: float | None = None
    off_threshold: float | None = None
    low: float | None = None
    high: float | None = None


class DeviceConfig(BaseModel):
    device_id: str
    name: str
    report_interval_s: int = 10
    sensors: list[SensorCfg] = Field(default_factory=list)
    actuators: list[ActuatorCfg] = Field(default_factory=list)
    rules: list[RuleCfg] = Field(default_factory=list)

    def reading_keys(self) -> set[str]:
        keys: set[str] = set()
        for s in self.sensors:
            if s.type == "dht":
                for m in s.metrics or []:
                    keys.add(f"{s.id}.{m}")
            else:
                keys.add(s.id)
        return keys

    @model_validator(mode="after")
    def _validate_references(self):
        actuator_ids = [a.id for a in self.actuators]
        if len(actuator_ids) != len(set(actuator_ids)):
            raise ValueError("duplicate actuator id")
        actuator_id_set = set(actuator_ids)
        sensor_ids = [s.id for s in self.sensors]
        if len(sensor_ids) != len(set(sensor_ids)):
            raise ValueError("duplicate sensor id")

        keys = self.reading_keys()
        driven: set[str] = set()
        for r in self.rules:
            if r.actuator not in actuator_id_set:
                raise ValueError(f"rule {r.id}: unknown actuator {r.actuator}")
            if r.input not in keys:
                raise ValueError(f"rule {r.id}: unknown input {r.input}")
            if r.actuator in driven:
                raise ValueError(f"actuator {r.actuator} driven by multiple rules")
            driven.add(r.actuator)

            if r.when in ("above", "below"):
                if r.on_threshold is None or r.off_threshold is None:
                    raise ValueError(
                        f"rule {r.id}: on_threshold and off_threshold required for '{r.when}'"
                    )
                if r.when == "above" and r.on_threshold < r.off_threshold:
                    raise ValueError(f"rule {r.id}: 'above' requires on_threshold >= off_threshold")
                if r.when == "below" and r.on_threshold > r.off_threshold:
                    raise ValueError(f"rule {r.id}: 'below' requires on_threshold <= off_threshold")
            else:  # between
                if r.low is None or r.high is None:
                    raise ValueError(f"rule {r.id}: low and high required for 'between'")
                if r.low > r.high:
                    raise ValueError(f"rule {r.id}: low must be <= high")
        return self
