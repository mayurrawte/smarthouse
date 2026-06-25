from sqlmodel import Session, select
from app.db import make_engine, init_db
from app.models import Device, Reading

def test_device_roundtrip_with_json_config():
    engine = make_engine("sqlite://")  # in-memory
    init_db(engine)
    with Session(engine) as s:
        s.add(Device(device_id="d1", name="Greenhouse",
                     config={"device_id": "d1", "name": "Greenhouse", "sensors": []}))
        s.commit()
    with Session(engine) as s:
        dev = s.get(Device, "d1")
        assert dev.name == "Greenhouse"
        assert dev.config["sensors"] == []


def test_reading_stores_payload():
    engine = make_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        s.add(Device(device_id="d1", name="x", config={}))
        s.add(Reading(device_id="d1", payload={"readings": {"soil1": 800}, "actuators": {"pump": True}}))
        s.commit()
    with Session(engine) as s:
        rows = s.exec(select(Reading).where(Reading.device_id == "d1")).all()
        assert len(rows) == 1
        assert rows[0].payload["actuators"]["pump"] is True
        assert rows[0].ts is not None
