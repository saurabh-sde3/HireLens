import os
import tempfile

os.environ.setdefault("HIRELENS_DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/hirelens_test")
os.environ["HIRELENS_ENV"] = "test"
os.environ["HIRELENS_LOCAL_STORAGE_DIR"] = tempfile.mkdtemp(prefix="hirelens-test-")
os.environ["HIRELENS_AI_PROVIDER"] = "heuristic"
os.environ["HIRELENS_RUN_WORKER_IN_PROCESS"] = "false"
os.environ["HIRELENS_REQUIRE_EMAIL_VERIFICATION"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, get_engine  # noqa: E402
from app import models  # noqa: E402,F401
from app import ratelimit  # noqa: E402

SAMPLES = os.path.join(os.path.dirname(__file__), "samples")


@pytest.fixture(scope="session", autouse=True)
def _schema():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean():
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, workspaces, memberships, jobs, candidates, tasks, audit_logs RESTART IDENTITY CASCADE"))
    ratelimit.reset()
    yield


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def sample(name: str) -> bytes:
    with open(os.path.join(SAMPLES, name), "rb") as f:
        return f.read()


@pytest.fixture
def auth(client):
    r = client.post("/api/auth/signup", json={"email": "rec@example.com", "password": "secret123", "full_name": "Rec Ruiter"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
