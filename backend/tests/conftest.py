import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-test-secret-test-secret-0123"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import current_user  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402


def _make_user(sub: str) -> int:
    with SessionLocal() as s:
        u = User(sub=sub, email=f"{sub}@example.com")
        s.add(u)
        s.commit()
        s.refresh(u)
        return u.id


@pytest.fixture()
def db_users():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return {"a": _make_user("a"), "b": _make_user("b")}


@pytest.fixture()
def client(db_users):
    """Client logged in as user A (auth dependency overridden)."""
    uid = db_users["a"]
    app.dependency_overrides[current_user] = lambda: User(id=uid, sub="a", email="a@example.com")
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def anon_client(db_users):
    return TestClient(app)
