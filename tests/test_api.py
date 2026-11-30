from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_experience_for_member():
    r = client.get("/v1/members/M003/experience", params={"asOf": "2026-11-26"})
    assert r.status_code == 200
    body = r.json()
    assert body["access"] == "GRANTED"
    assert {p["programId"] for p in body["programs"]} == {"help_me_decide", "muscle_joint_care"}
    assert body["trace"] is None


def test_unauthorized_proxy_gets_403():
    r = client.get("/v1/members/M004/experience", params={"asOf": "2026-11-26", "viewerId": "M001"})
    assert r.status_code == 403
    assert r.json()["access"] == "DENIED"


def test_unknown_member_gets_404():
    assert client.get("/v1/members/M999/experience").status_code == 404


def test_trace_requires_internal_scope():
    params = {"asOf": "2026-11-26", "includeTrace": "true"}
    assert client.get("/v1/members/M006/experience", params=params).status_code == 403
    r = client.get("/v1/members/M006/experience", params=params, headers={"X-Caller-Scope": "internal"})
    assert r.status_code == 200 and r.json()["trace"]


def test_client_configuration_is_internal_only():
    assert client.get("/v1/clients/emp-lone-star-freight/configuration").status_code == 403
    r = client.get("/v1/clients/emp-lone-star-freight/configuration", headers={"X-Caller-Scope": "internal"})
    assert r.status_code == 200 and r.json()["dependentsEligible"] is True
