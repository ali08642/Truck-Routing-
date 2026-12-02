from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from api.services.providers.http import UpstreamRateLimitError

URL = "/api/weather/heatmap/"
DEPARTURE = (timezone.now() + timedelta(hours=3)).replace(minute=0, second=0, microsecond=0)


@pytest.fixture
def client():
    return APIClient()


def body(**overrides):
    data = {
        "routes": [
            [[32.78, -96.8], [31.2, -96.0], [29.76, -95.37]],
            [[32.78, -96.8], [31.5, -95.0], [29.76, -95.37]],
        ],
        "departure_time": DEPARTURE.isoformat(),
        "load_lb": 40000,
    }
    data.update(overrides)
    return data


def test_returns_49_frames_with_consistent_shapes(client):
    res = client.post(URL, body(), format="json")
    assert res.status_code == 200
    d = res.json()
    n = len(d["cells"])
    assert d["hours"] == 48
    assert 4 <= n <= 120
    assert len(d["risk"]) == 49
    assert all(len(frame) == n for frame in d["risk"])
    assert "wind_mph" not in d and "rain_in_hr" not in d and "snow_in_hr" not in d
    assert all(0 <= v <= 4 for frame in d["risk"] for v in frame)


def test_heavier_load_never_lowers_risk(client):
    light = client.post(URL, body(load_lb=20000), format="json").json()["risk"]
    heavy = client.post(URL, body(load_lb=80000), format="json").json()["risk"]
    assert all(h >= l for lf, hf in zip(light, heavy) for l, h in zip(lf, hf))


def test_heatmap_always_returns_hours_zero_through_48(client):
    d = client.post(URL, body(), format="json").json()
    assert len(d["risk"]) == 49


def test_upstream_rate_limit_returns_503(client, monkeypatch):
    def rate_limited():
        raise UpstreamRateLimitError("quota exceeded")

    monkeypatch.setattr("api.heatmap_api.get_providers", rate_limited)
    response = client.post(URL, body(), format="json")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "A live provider is temporarily rate-limited. Please try again later."
    )


@pytest.mark.parametrize(
    "override",
    [
        {"load_lb": 999999},
        {"routes": []},
        {"routes": [[[120, 0], [0, 0]]]},
        {"routes": [[[10, 0]]]},
        {"routes": [[[0, 0], [0, 170]]]},
        {"routes": [[[0, 0], [0, 1]]] * 4},
        {"departure_time": "2020-01-01T00:00:00Z"},
        {"departure_time": (timezone.now() + timedelta(days=11)).isoformat()},
    ],
)
def test_bad_input_is_400(client, override):
    assert client.post(URL, body(**override), format="json").status_code == 400
