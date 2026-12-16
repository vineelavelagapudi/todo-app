from app.auth import current_user, make_token
from app.main import app
from app.models import User
from fastapi.testclient import TestClient


def test_crud(client):
    r = client.post("/api/tasks", json={"title": "Learn FastAPI"})
    assert r.status_code == 201
    tid = r.json()["id"]
    assert r.json()["status"] == "todo"

    assert client.put(f"/api/tasks/{tid}", json={"status": "done"}).json()["status"] == "done"
    assert client.get(f"/api/tasks/{tid}").json()["title"] == "Learn FastAPI"
    assert len(client.get("/api/tasks").json()) == 1
    assert client.get("/api/tasks?status=todo").json() == []
    assert client.delete(f"/api/tasks/{tid}").status_code == 204
    assert client.get("/api/tasks").json() == []


def test_validation(client):
    assert client.post("/api/tasks", json={"title": ""}).status_code == 422
    assert client.post("/api/tasks", json={"title": "x" * 201}).status_code == 422
    tid = client.post("/api/tasks", json={"title": "ok"}).json()["id"]
    assert client.put(f"/api/tasks/{tid}", json={"status": "bogus"}).status_code == 422


def test_not_found(client):
    assert client.put("/api/tasks/999", json={"title": "x"}).status_code == 404
    assert client.delete("/api/tasks/999").status_code == 404


def test_requires_auth(anon_client):
    assert anon_client.get("/api/tasks").status_code == 401
    assert anon_client.get("/api/auth/me").status_code == 401


def test_bearer_token_auth(anon_client, db_users):
    h = {"Authorization": f"Bearer {make_token(db_users['a'])}"}
    assert anon_client.post("/api/tasks", json={"title": "via token"}, headers=h).status_code == 201
    assert anon_client.get("/api/tasks", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_users_cannot_see_each_others_tasks(client, db_users):
    tid = client.post("/api/tasks", json={"title": "private"}).json()["id"]
    other = db_users["b"]
    app.dependency_overrides[current_user] = lambda: User(id=other, sub="b", email="b@example.com")
    c2 = TestClient(app)
    assert c2.get("/api/tasks").json() == []
    assert c2.get(f"/api/tasks/{tid}").status_code == 404
    assert c2.delete(f"/api/tasks/{tid}").status_code == 404


def test_openapi_and_health(anon_client):
    assert anon_client.get("/healthz").json() == {"ok": True}
    spec = anon_client.get("/api/openapi.json").json()
    assert "/api/tasks" in spec["paths"]
    assert anon_client.get("/api/docs").status_code == 200
