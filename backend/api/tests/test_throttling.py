from types import SimpleNamespace

from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.test import APIRequestFactory
from rest_framework.throttling import AnonRateThrottle

from api.throttling import ConfigurableThrottleMixin, PerHourThrottle, PerMinuteThrottle


@override_settings(REST_FRAMEWORK={"NUM_PROXIES": 1})
def test_throttle_uses_forwarded_client_ip_when_one_proxy_is_configured():
    request = APIRequestFactory().get(
        "/api/routes/analyze/",
        HTTP_X_FORWARDED_FOR="198.51.100.24",
        REMOTE_ADDR="10.0.0.5",
    )

    assert AnonRateThrottle().get_ident(request) == "198.51.100.24"


@override_settings(REST_FRAMEWORK={"NUM_PROXIES": 0})
def test_throttle_can_use_remote_address_when_forwarding_is_not_trusted():
    request = APIRequestFactory().get(
        "/api/routes/analyze/",
        HTTP_X_FORWARDED_FOR="198.51.100.24",
        REMOTE_ADDR="10.0.0.5",
    )

    assert AnonRateThrottle().get_ident(request) == "10.0.0.5"


@override_settings(API_THROTTLING_ENABLED=True)
def test_views_apply_both_configured_throttle_windows():
    throttles = ConfigurableThrottleMixin().get_throttles()
    assert [type(throttle) for throttle in throttles] == [PerMinuteThrottle, PerHourThrottle]


@override_settings(API_THROTTLING_ENABLED=False)
@override_settings(API_THROTTLING_ENABLED=True, API_THROTTLE_PER_MINUTE="2/min", API_THROTTLE_PER_HOUR="200/hour")
def test_analyze_endpoint_returns_429_after_limit():
    client = APIClient()
    payload = {
        "origin": "Dallas, TX",
        "destination": "Houston, TX",
        "departure_time": (timezone.now() + timedelta(hours=3)).isoformat(),
        "load_lb": 40000,
    }
    assert client.post("/api/routes/analyze/", payload, format="json").status_code == 200
    assert client.post("/api/routes/analyze/", payload, format="json").status_code == 200
    assert client.post("/api/routes/analyze/", payload, format="json").status_code == 429


def test_throttling_can_be_disabled_for_shared_proxy_ip():
    assert ConfigurableThrottleMixin().get_throttles() == []