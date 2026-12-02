import socket

import pytest
from django.core.cache import cache



def pytest_configure(config):
    config.addinivalue_line("markers", "live: opt out of hermetic network blocking")


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, settings, request):
    settings.ROUTING_PROVIDER = "fake"
    settings.TOMTOM_API_KEY = ""
    settings.ORS_API_KEY = ""
    settings.TOMTOM_BASE_URL = "https://tomtom.test"
    settings.ORS_BASE_URL = "https://ors.test"
    settings.OPEN_METEO_URL = "https://meteo.test/v1/forecast"
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "pytest-isolated",
        }
    }
    settings.API_THROTTLING_ENABLED = False
    settings.MAX_DEPARTURE_LEAD_DAYS = 10
    settings.MAX_FORECAST_HOURS = 360
    cache.clear()  # weather cache must not leak between tests
    monkeypatch.setattr("api.services.providers.http.RETRY_BACKOFF_SECONDS", 0)

    if request.node.get_closest_marker("live") is None:
        def block_network(*args, **kwargs):
            raise AssertionError("Real network access is blocked in hermetic tests.")

        monkeypatch.setattr(socket, "create_connection", block_network)
        monkeypatch.setattr(socket.socket, "connect", block_network)
