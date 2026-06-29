import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from .api import router
from .db import engine, init_db
from .models import Reading
from .mqtt_bridge import MqttBridge


async def _store_telemetry(device_id: str, payload: dict):
    with Session(engine) as session:
        session.add(Reading(device_id=device_id, payload=payload))
        session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.device_status = {}
    app.state.overrides = {}  # device_id -> {actuator_id: "on"|"off"}
    if os.getenv("MQTT_DISABLED") == "1":
        app.state.bridge = None
        yield
        return
    host = os.getenv("MQTT_BROKER_HOST", "test.mosquitto.org")
    port = int(os.getenv("MQTT_BROKER_PORT", "1883"))

    async def on_status(device_id: str, status: str):
        app.state.device_status[device_id] = status

    bridge = MqttBridge(host, port, _store_telemetry, on_status=on_status)
    app.state.bridge = bridge
    task = asyncio.create_task(bridge.run())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="smarthouse-v2", lifespan=lifespan)
app.include_router(router)

# Static dashboard (created in Task 6). html=True serves index.html at "/".
_web_dir = os.path.join(os.path.dirname(__file__), "..", "..", "web")
if os.path.isdir(_web_dir):
    app.mount("/", StaticFiles(directory=_web_dir, html=True), name="web")
