import os
import pytest

os.environ["MQTT_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///./test_smarthouse.db"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Fresh DB file per test run
    db_file = tmp_path / "t.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    # Import after env is set so the engine binds to the test DB
    import importlib
    import app.db as db
    importlib.reload(db)
    import app.api as api
    importlib.reload(api)
    import app.main as main
    importlib.reload(main)
    from fastapi.testclient import TestClient
    with TestClient(main.app) as c:
        yield c
