"""API tests - run against the running stack (docker compose up -d)."""
import os
import time

import pytest
import requests

BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")


@pytest.fixture(scope="module")
def auth():
    r = requests.post(BASE_URL + "/api/login", json={"username": "admin", "password": "admin123"}, timeout=10)
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_health_shows_db_connected():
    r = requests.get(BASE_URL + "/api/health", timeout=10)
    assert r.status_code == 200
    assert r.json()["database"] == "connected"


def test_login_rejects_wrong_password():
    r = requests.post(BASE_URL + "/api/login", json={"username": "admin", "password": "wrong"}, timeout=10)
    assert r.status_code == 401


@pytest.mark.parametrize("path", ["incidents", "assets", "team", "activity", "stats"])
def test_endpoints_require_token(path):
    assert requests.get(f"{BASE_URL}/api/{path}", timeout=10).status_code == 401


def test_incident_lifecycle_with_assignee(auth):
    team = requests.get(BASE_URL + "/api/team", headers=auth, timeout=10).json()
    assert team, "seed data should contain team members"
    r = requests.post(BASE_URL + "/api/incidents", headers=auth, timeout=10,
                      json={"title": "pytest incident", "severity": "High", "asset": "ci", "assignee_id": team[0]["id"]})
    assert r.status_code == 201
    assert r.json()["assignee_name"] == team[0]["name"]
    iid = r.json()["id"]

    r = requests.put(f"{BASE_URL}/api/incidents/{iid}", headers=auth, json={"status": "Resolved"}, timeout=10)
    assert r.status_code == 200 and r.json()["status"] == "Resolved"

    assert requests.delete(f"{BASE_URL}/api/incidents/{iid}", headers=auth, timeout=10).status_code == 200
    assert requests.delete(f"{BASE_URL}/api/incidents/{iid}", headers=auth, timeout=10).status_code == 404


def test_incident_validation(auth):
    bad = requests.post(BASE_URL + "/api/incidents", headers=auth, json={"title": "x", "severity": "Nope"}, timeout=10)
    assert bad.status_code == 400
    empty = requests.post(BASE_URL + "/api/incidents", headers=auth, json={"title": "  "}, timeout=10)
    assert empty.status_code == 400


def test_incident_search_and_filter(auth):
    r = requests.get(BASE_URL + "/api/incidents?severity=Critical", headers=auth, timeout=10)
    assert r.status_code == 200 and all(i["severity"] == "Critical" for i in r.json())
    r = requests.get(BASE_URL + "/api/incidents?q=sql", headers=auth, timeout=10)
    assert any("SQL" in i["title"] for i in r.json())


def test_asset_crud_and_duplicate_protection(auth):
    name = "pytest-asset-%d" % int(time.time())
    r = requests.post(BASE_URL + "/api/assets", headers=auth, timeout=10,
                      json={"name": name, "type": "Server", "criticality": "High", "owner": "qa"})
    assert r.status_code == 201
    aid = r.json()["id"]
    dup = requests.post(BASE_URL + "/api/assets", headers=auth, json={"name": name}, timeout=10)
    assert dup.status_code == 409
    assert requests.post(BASE_URL + "/api/assets", headers=auth, json={"name": "z", "type": "Toaster"}, timeout=10).status_code == 400
    r = requests.put(f"{BASE_URL}/api/assets/{aid}", headers=auth, json={"criticality": "Low"}, timeout=10)
    assert r.status_code == 200 and r.json()["criticality"] == "Low"
    assert requests.delete(f"{BASE_URL}/api/assets/{aid}", headers=auth, timeout=10).status_code == 200


def test_team_crud_and_email_validation(auth):
    bad = requests.post(BASE_URL + "/api/team", headers=auth, json={"name": "Bad", "email": "nope"}, timeout=10)
    assert bad.status_code == 400
    r = requests.post(BASE_URL + "/api/team", headers=auth, timeout=10,
                      json={"name": "Pytest User", "email": "pytest@example.com", "role": "Developer"})
    assert r.status_code == 201
    mid = r.json()["id"]
    assert requests.delete(f"{BASE_URL}/api/team/{mid}", headers=auth, timeout=10).status_code == 200


def test_activity_log_records_changes(auth):
    r = requests.post(BASE_URL + "/api/incidents", headers=auth, json={"title": "audit-check-incident"}, timeout=10)
    iid = r.json()["id"]
    log = requests.get(BASE_URL + "/api/activity?limit=10", headers=auth, timeout=10).json()
    assert any("audit-check-incident" in e["detail"] and e["action"] == "created" for e in log)
    requests.delete(f"{BASE_URL}/api/incidents/{iid}", headers=auth, timeout=10)


def test_stats_endpoint(auth):
    body = requests.get(BASE_URL + "/api/stats", headers=auth, timeout=10).json()
    assert set(body["by_severity"]) == {"Low", "Medium", "High", "Critical"}
    assert {"total", "assets", "team", "open_critical", "resolution_rate"} <= set(body)


def test_csv_export(auth):
    r = requests.get(BASE_URL + "/api/reports/incidents.csv", headers=auth, timeout=10)
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("id,title,asset,severity,status,assignee")
