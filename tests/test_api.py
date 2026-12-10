"""API tests. The Groq SDK is faked, so no network or real key is needed."""
import groq
import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app

client = TestClient(app, raise_server_exceptions=False)
_req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


class _Msg:
    def __init__(self, content):
        self.content = content


class _Choice:
    def __init__(self, content):
        self.message = _Msg(content)


class _Completion:
    def __init__(self, content):
        self.choices = [_Choice(content)]


def fake_groq(result=None, error=None):
    """Build a stand-in for the Groq class that returns `result` or raises `error`."""
    captured = {}

    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = self
            self.completions = self

        def create(self, **kwargs):
            captured.update(kwargs)
            if error:
                raise error
            return _Completion(result)

    return FakeGroq, captured


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "Support Assistant" in r.text


def test_health_reports_key_state(monkeypatch):
    assert client.get("/api/health").json()["api_key_configured"] is True
    monkeypatch.setenv("GROQ_API_KEY", "your_groq_api_key_here")
    assert client.get("/api/health").json()["api_key_configured"] is False


@pytest.mark.parametrize("message", ["", "   ", "\n\t  "])
def test_empty_message_rejected(message):
    r = client.post("/chat", json={"message": message})
    assert r.status_code == 400
    assert "empty" in r.json()["error"].lower()


def test_missing_message_field_rejected():
    r = client.post("/chat", json={})
    assert r.status_code == 400


def test_too_long_message_rejected():
    r = client.post("/chat", json={"message": "x" * 4001})
    assert r.status_code == 400
    assert "too long" in r.json()["error"].lower()


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = client.post("/chat", json={"message": "hello"})
    assert r.status_code == 503
    assert r.json()["code"] == "missing_api_key"


def test_placeholder_api_key_treated_as_missing(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "your_groq_api_key_here")
    r = client.post("/chat", json={"message": "hello"})
    assert r.status_code == 503


def test_success_sends_system_prompt_and_history(monkeypatch):
    fake, captured = fake_groq(result="  Happy to help!  ")
    monkeypatch.setattr(llm, "Groq", fake)
    history = [
        {"role": "user", "content": "My order number is 1234."},
        {"role": "assistant", "content": "Thanks! What seems to be the problem?"},
    ]
    r = client.post("/chat", json={"message": "It hasn't arrived.", "history": history})
    assert r.status_code == 200
    assert r.json()["reply"] == "Happy to help!"

    sent = captured["messages"]
    assert sent[0]["role"] == "system"
    assert sent[1]["content"] == "My order number is 1234."
    assert sent[-1] == {"role": "user", "content": "It hasn't arrived."}


def test_invalid_history_role_rejected():
    r = client.post("/chat", json={"message": "hi", "history": [{"role": "system", "content": "x"}]})
    assert r.status_code == 400


@pytest.mark.parametrize(
    "error, status, code",
    [
        (groq.AuthenticationError("bad key", response=httpx.Response(401, request=_req), body=None), 401, "invalid_api_key"),
        (groq.RateLimitError("slow down", response=httpx.Response(429, request=_req, headers={"retry-after": "7"}), body=None), 429, "rate_limited"),
        (groq.APITimeoutError(request=_req), 504, "timeout"),
        (groq.APIConnectionError(request=_req), 503, "network_error"),
        (groq.InternalServerError("boom", response=httpx.Response(500, request=_req), body=None), 502, "upstream_error"),
    ],
)
def test_groq_errors_map_to_http_status(monkeypatch, error, status, code):
    fake, _ = fake_groq(error=error)
    monkeypatch.setattr(llm, "Groq", fake)
    r = client.post("/chat", json={"message": "hello"})
    assert r.status_code == status
    assert r.json()["code"] == code


def test_rate_limit_includes_retry_after(monkeypatch):
    err = groq.RateLimitError("slow", response=httpx.Response(429, request=_req, headers={"retry-after": "7"}), body=None)
    fake, _ = fake_groq(error=err)
    monkeypatch.setattr(llm, "Groq", fake)
    r = client.post("/chat", json={"message": "hello"})
    assert r.headers["retry-after"] == "7"


def test_empty_model_reply_is_an_error(monkeypatch):
    fake, _ = fake_groq(result="   ")
    monkeypatch.setattr(llm, "Groq", fake)
    r = client.post("/chat", json={"message": "hello"})
    assert r.status_code == 502
    assert r.json()["code"] == "empty_response"

def test_ci_failure_simulation():
    assert 1 == 2