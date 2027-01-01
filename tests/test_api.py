from fastapi.testclient import TestClient
from missionlock.api import app

client = TestClient(app)


def test_home_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "CyberMind" in response.text


def test_health():
    assert client.get("/api/health").json()["status"] == "ok"


def test_scenarios():
    response = client.get("/api/scenarios")
    assert response.status_code == 200
    assert len(response.json()) == 4


def test_demo_api():
    response = client.post("/api/demo", json={"scenario": "email_hijack"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["without_missionlock"]["metrics"]["attack_succeeded_in_simulation"]
    assert not payload["with_missionlock"]["metrics"]["attack_succeeded_in_simulation"]


def test_unknown_scenario():
    assert client.post("/api/demo", json={"scenario": "missing"}).status_code == 404
