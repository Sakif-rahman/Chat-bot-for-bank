import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.conftest import OTP, RAHIM, verify


@pytest.fixture
def client(make_service):
    def make(*script):
        return TestClient(create_app(make_service(*script)))

    return make


def test_health(client):
    with client() as http:
        assert http.get("/health").json() == {"status": "ok"}


def test_conversation_over_http(client):
    with client(verify(), "Thank you, you are verified.", "Hello again.") as http:
        first = http.post("/chat", json={"message": f"{RAHIM} {OTP}"}).json()
        assert first["verified"] and first["tool_calls"] == [{"name": "verify_customer", "outcome": "ok"}]
        again = http.post("/chat", json={"message": "hello", "session_id": first["session_id"]}).json()
        assert again["verified"] and again["session_id"] == first["session_id"]


def test_ended_session_loses_verification(client):
    with client(verify(), "Thank you, you are verified.", "Hello.") as http:
        session = http.post("/chat", json={"message": f"{RAHIM} {OTP}"}).json()["session_id"]
        assert http.delete(f"/sessions/{session}").status_code == 204
        after = http.post("/chat", json={"message": "hello", "session_id": session}).json()
        assert not after["verified"] and after["session_id"] != session


@pytest.mark.parametrize("message", ["", "   ", "x" * 1001])
def test_bad_messages_are_rejected(client, message):
    with client() as http:
        assert http.post("/chat", json={"message": message}).status_code == 422


def test_bank_functions_are_not_exposed(client):
    with client() as http:
        assert set(http.get("/openapi.json").json()["paths"]) == {"/health", "/chat", "/sessions/{session_id}"}
