import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ValidationError
from sqlmodel import Session, select

from .db import get_session
from .models import Device, Reading
from .schemas import DeviceConfig

router = APIRouter(prefix="/api")


class CreateDevice(BaseModel):
    name: str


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
