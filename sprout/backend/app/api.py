import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ValidationError
from sqlmodel import Session, select

from .db import get_session
from .models import Device, Reading
from .presets import PRESETS
from .schemas import DeviceConfig

router = APIRouter(prefix="/api")


class CreateDevice(BaseModel):
    name: str


class RenameDevice(BaseModel):
    name: str


class CommandBody(BaseModel):
    actuator: str
    mode: Literal["on", "off", "auto"]


def _default_config(device_id: str, name: str) -> dict:
    return {
        "device_id": device_id, "name": name, "report_interval_s": 10,
        "sensors": [], "actuators": [], "rules": [],
    }


@router.post("/devices")
def create_device(body: CreateDevice, session: Session = Depends(get_session)):
    device_id = uuid.uuid4().hex
    cfg = _default_config(device_id, body.name)
    dev = Device(device_id=device_id, name=body.name, config=cfg)
    session.add(dev)
    session.commit()
    session.refresh(dev)
    return dev


@router.get("/devices")
def list_devices(session: Session = Depends(get_session)):
    return session.exec(select(Device)).all()


@router.get("/devices/{device_id}")
def get_device(device_id: str, session: Session = Depends(get_session)):
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    return dev


@router.put("/devices/{device_id}/config")
async def update_config(device_id: str, config: dict, request: Request,
                        session: Session = Depends(get_session)):
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    config["device_id"] = device_id  # device_id is owned by the server
    try:
        validated = DeviceConfig.model_validate(config)
    except ValidationError as exc:
        detail = [
            {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
            for e in exc.errors()
        ]
        raise HTTPException(status_code=422, detail=detail)
    dev.config = validated.model_dump()
    session.add(dev)
    session.commit()

    bridge = getattr(request.app.state, "bridge", None)
    if bridge is not None and getattr(bridge, "connected", False):
        await bridge.publish_config(device_id, dev.config)
    return dev.config


@router.get("/devices/{device_id}/telemetry")
def get_telemetry(device_id: str, limit: int = 100, session: Session = Depends(get_session)):
    rows = session.exec(
        select(Reading).where(Reading.device_id == device_id)
        .order_by(Reading.id.desc()).limit(limit)
    ).all()
    return list(reversed(rows))


@router.get("/devices/{device_id}/status")
def get_status(device_id: str, request: Request):
    statuses = getattr(request.app.state, "device_status", {})
    return {"status": statuses.get(device_id, "unknown")}


@router.get("/presets")
def list_presets():
    """Starter configs — apply one to turn a device into a greenhouse,
    plant waterer, or mushroom chamber."""
    return PRESETS


@router.patch("/devices/{device_id}")
async def rename_device(device_id: str, body: RenameDevice, request: Request,
                        session: Session = Depends(get_session)):
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    dev.name = body.name
    cfg = dict(dev.config)
    cfg["name"] = body.name
    dev.config = cfg
    session.add(dev)
    session.commit()
    session.refresh(dev)
    bridge = getattr(request.app.state, "bridge", None)
    if bridge is not None and getattr(bridge, "connected", False):
        await bridge.publish_config(device_id, dev.config)
    return dev


@router.delete("/devices/{device_id}", status_code=204)
async def delete_device(device_id: str, request: Request,
                        session: Session = Depends(get_session)):
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    for reading in session.exec(select(Reading).where(Reading.device_id == device_id)).all():
        session.delete(reading)
    session.delete(dev)
    session.commit()
    getattr(request.app.state, "device_status", {}).pop(device_id, None)
    getattr(request.app.state, "overrides", {}).pop(device_id, None)
    bridge = getattr(request.app.state, "bridge", None)
    if bridge is not None and getattr(bridge, "connected", False):
        await bridge.clear_retained(device_id)
    return None


@router.get("/devices/{device_id}/command")
def get_overrides(device_id: str, request: Request):
    """The device's current manual overrides: {actuator_id: "on"|"off"}."""
    overrides = getattr(request.app.state, "overrides", {})
    return overrides.get(device_id, {})


@router.post("/devices/{device_id}/command")
async def send_command(device_id: str, body: CommandBody, request: Request,
                       session: Session = Depends(get_session)):
    """Force an actuator on/off, or 'auto' to release it back to the rules.
    Stores the full override map and pushes it (retained) to the device."""
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(status_code=404, detail="device not found")
    actuator_ids = {a["id"] for a in dev.config.get("actuators", [])}
    if body.actuator not in actuator_ids:
        raise HTTPException(status_code=400, detail=f"unknown actuator {body.actuator}")
    overrides = request.app.state.overrides.setdefault(device_id, {})
    if body.mode == "auto":
        overrides.pop(body.actuator, None)
    else:
        overrides[body.actuator] = body.mode
    bridge = getattr(request.app.state, "bridge", None)
    if bridge is not None and getattr(bridge, "connected", False):
        await bridge.publish_command(device_id, overrides)
    return overrides
