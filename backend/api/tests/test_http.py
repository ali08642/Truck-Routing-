import requests

from api.services.providers import http
from api.services.providers.http import UpstreamRateLimitError


class Response:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self.payload = payload
        self.headers = headers or {}
        self.text = str(payload)

    def json(self):
        return self.payload


class QueueSession:
    def __init__(self, items):
        self.items = list(items)
        self.calls = 0

    def request(self, *args, **kwargs):
        self.calls += 1
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_429_fails_immediately_without_retry_or_retry_after_sleep(monkeypatch):
    delays = []
    monkeypatch.setattr(http.time, "sleep", delays.append)
    session = QueueSession(
        [Response(429, {"error": "slow down"}, {"Retry-After": "26869"})]
    )

    try:
        http.request_json(session, "GET", "https://api.test/path", retries=2)
    except UpstreamRateLimitError as exc:
        assert exc.status == 429
    else:
        raise AssertionError("Expected rate-limit failure")

    assert delays == []
    assert session.calls == 1


def test_exponential_backoff_uses_three_total_attempts(monkeypatch):
    delays = []
    monkeypatch.setattr(http, "RETRY_BACKOFF_SECONDS", 0.1)
    monkeypatch.setattr(http.time, "sleep", delays.append)
    monkeypatch.setattr(http.random, "uniform", lambda low, high: 0)
    session = QueueSession([Response(503), Response(500), Response(200, {"ok": True})])

    assert http.request_json(session, "GET", "https://api.test/path") == {"ok": True}
    assert delays == [0.1, 0.2]
    assert session.calls == 3


def test_network_errors_are_retried_three_times(monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(http.random, "uniform", lambda low, high: 0)
    session = QueueSession([requests.Timeout(), requests.ConnectionError(), requests.Timeout()])

    try:
        http.request_json(session, "GET", "https://api.test/path")
    except Exception as exc:
        assert "Could not reach" in str(exc)
    else:
        raise AssertionError("Expected request failure after retries")
    assert session.calls == 3


def test_secret_query_parameters_are_redacted():
    text = "https://api.test/path?key=tomtom-secret&api_key=ors-secret&apiKey=geo-secret&x=1"
    redacted = http.redact_sensitive(text)
    assert "tomtom-secret" not in redacted
    assert "ors-secret" not in redacted
    assert "geo-secret" not in redacted
    assert "[REDACTED]" in redacted