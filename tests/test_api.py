"""FastAPI endpoints, input validation, API-key protection and log redaction."""
import logging

import pytest
from fastapi.testclient import TestClient

from backend.logging_config import RedactingFilter, redact
from backend.main import app
from tests.conftest import CLEAN, SOURCE

GEN = CLEAN.replace("after 30 days", "after 14 days")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("REVIEW_API_KEY", raising=False)
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_review_then_correct_by_review_id(client):
    r = client.post("/review", json={"source": SOURCE, "generated": GEN})
    assert r.status_code == 200
    body = r.json()
    assert [f["error_type"] for f in body["result"]["findings"]] == ["inconsistent_value"]
    c = client.post("/corrections", json={"source": SOURCE, "generated": GEN, "review_id": body["review_id"]})
    assert c.status_code == 200 and "after 30 days" in c.json()["corrected_text"]
    assert client.get(f"/reviews/{body['review_id']}").status_code == 200


def test_input_validation(client):
    assert client.post("/review", json={"source": "", "generated": GEN}).status_code == 422
    assert client.post("/review", json={"source": SOURCE, "generated": "x" * 60_000}).status_code == 422
    assert client.post("/review", json={"source": SOURCE, "generated": GEN, "prompt_version": "v9"}).status_code == 422
    assert client.post("/review", json={"source": "no requirement lines", "generated": GEN}).status_code == 422


def test_llm_review_without_key_fails_safely(client):
    body = client.post("/review", json={"source": SOURCE, "generated": GEN, "reviewer": "llm", "prompt_version": "v3"}).json()
    assert body["result"]["findings"] == [] and "no API key" in body["result"]["error"]


def test_service_api_key_is_enforced(client, monkeypatch):
    monkeypatch.setenv("REVIEW_API_KEY", "test-key-123")
    assert client.get("/prompts").status_code == 401
    assert client.get("/prompts", headers={"X-API-Key": "test-key-123"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_evaluation_results_endpoints(client):
    rows = client.get("/evaluations/results").json()
    assert {r["reviewer"] for r in rows} == {"deterministic", "v1", "v2", "v3"}
    assert client.get("/evaluations/results/dev/nobody").status_code == 422


def test_logs_redact_secrets():
    assert "sk-ant-abc" not in redact("key=sk-ant-abcdefghijklmnop")
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "auth Bearer abcdefghijkl123 %s", ("ok",), None)
    RedactingFilter().filter(record)
    assert "abcdefghijkl123" not in record.msg and "[REDACTED]" in record.msg
