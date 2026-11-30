"""HTTP contract tests: run against the API with a loaded Postgres (CI integration job)."""
import os

import pytest

fastapi = pytest.importorskip("fastapi")
if not os.environ.get("DATABASE_URL"):
    pytest.skip("needs DATABASE_URL", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

BODY = {"courses": [{"course": "SC/MATH 1013"}, {"course": "AP/ECON 1XXX", "credits": 3, "source": "transfer"},
                    {"course": "SC/MATH 2022", "status": "failed"}], "options": ["Optimization"]}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/ready")
    assert r.status_code == 200 and r.json()["data_run"] is not None


def test_reference_is_cacheable(client):
    r = client.get("/v1/years")
    assert r.status_code == 200 and "FW25/26" in [y["year"] for y in r.json()]
    assert "max-age" in r.headers["cache-control"] and r.headers["etag"].startswith('W/"run-')
    progs = client.get("/v1/years/FW25/26/programs").json()
    assert progs[0]["pid"] == "P-DS"
    assert client.get("/v1/years/FW25/26/programs/P-DS/options").status_code == 200


def test_check(client):
    r = client.post("/v1/years/FW25/26/programs/P-DS/check", json=BODY)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["year"] == "FW25/26" and out["sections"]
    assert {c["course"]: c["source"] for c in out["courses"]}["AP/ECON 1XXX"] == "transfer"
    assert r.headers["x-request-id"]


def test_validation_and_errors(client):
    assert client.post("/v1/years/FW25/26/programs/P-DS/check", json={"courses": [{"course": "hello"}]}).status_code == 422
    too_many = {"courses": [{"course": "SC/MATH 1013"}] * 151}
    assert client.post("/v1/years/FW25/26/programs/P-DS/check", json=too_many).status_code == 422
    assert client.get("/v1/years/FW99/00/programs").status_code == 404
    assert client.get("/v1/years/XX/YY/programs").status_code == 404
    assert client.post("/v1/years/FW25/26/programs/nope/check", json=BODY).status_code == 404


def test_eligible_and_parse(client):
    r = client.post("/v1/years/FW25/26/programs/P-DS/eligible", json={**BODY, "rule_id": "General Education:A.1.1"})
    assert r.status_code == 200 and r.json()["total"] > 0
    r = client.post("/v1/years/FW25/26/transcripts/parse", json={"text": "FW23 SC MATH 1013 3.00 A"})
    assert [c["course"] for c in r.json()["courses"]] == ["SC/MATH 1013"]
