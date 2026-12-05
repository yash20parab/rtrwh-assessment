import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["RTRWH_ONLINE"] = "0"          # tests never touch the network


@pytest.fixture
def rules():
    from backend import engine
    return engine.load_rules()


@pytest.fixture
def mumbai_rain():
    from backend import rainfall
    rainfall._cache.clear()
    return rainfall.get_rainfall(19.076, 72.878)


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import rainfall
    from backend.app import app
    monkeypatch.setenv("RTRWH_DB", str(tmp_path / "test.db"))
    rainfall._cache.clear()
    return TestClient(app)
