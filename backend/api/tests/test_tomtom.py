import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import requests
import responses

from api.services.providers.base import LocationNotFound, ProviderError
from api.services.providers.tomtom import TomTomProvider
from routing_core.geo import route_overlap, simplify

BASE = "https://tomtom.test"
ORIGIN, DESTINATION = (32.0, -96.0), (35.0, -96.0)
FIXTURE = Path(__file__).parent / "fixtures" / "tomtom_routes.json"


def recorded_routes():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def provider():
    return TomTomProvider("TEST_KEY", base_url=BASE, country_set="US")


@responses.activate
def test_geocoder_returns_resolved_address_and_lat_lon(provider):
    responses.add(
        responses.GET,
        f"{BASE}/search/2/geocode/Springfield%2C%20MO.json",
        json={
            "results": [
                {
                    "position": {"lat": 37.20896, "lon": -93.2923},
                    "address": {"freeformAddress": "Springfield, MO, United States"},
                }
            ]
        },
    )

    result = provider.geocode("Springfield, MO")

    assert result.coordinates == (37.20896, -93.2923)
    assert result.resolved_address == "Springfield, MO, United States"
    params = parse_qs(urlparse(responses.calls[0].request.url).query)
    assert params["countrySet"] == ["US"]
    assert params["limit"] == ["1"]


@responses.activate
def test_geocoder_returns_not_found_when_no_result(provider):
    responses.add(
        responses.GET,
        f"{BASE}/search/2/geocode/Atlantis.json",
        json={"results": []},
    )

    with pytest.raises(LocationNotFound):
        provider.geocode("Atlantis")


def test_geocoder_accepts_lat_lon_without_network(provider):
    result = provider.geocode("32.0,-96.0")

    assert result.coordinates == ORIGIN
    assert result.resolved_address == "32.0,-96.0"


@responses.activate
def test_routes_use_truck_mode_progress_and_best_first(provider):
    responses.add(
        responses.GET,
        f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:35.000000,-96.000000/json",
        json=recorded_routes(),
    )

    routes = provider.get_routes(
        ORIGIN, DESTINATION, datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
    )

    assert 1 <= len(routes) <= 3
    assert routes[0].duration_hours == min(route.duration_hours for route in routes)
    assert routes[0].progress is not None
    assert routes[0].progress[1].distance_miles == pytest.approx(175000 / 1609.344)
    params = parse_qs(urlparse(responses.calls[0].request.url).query)
    assert params["travelMode"] == ["truck"]
    assert params["vehicleCommercial"] == ["true"]
    assert params["routeType"] == ["fastest"]
    assert params["maxAlternatives"] == ["3"]
    assert params["extendedRouteRepresentation"] == ["distance", "travelTime"]
    assert params["departAt"] == ["2026-12-02T12:00:00+00:00"]

    simplified = [simplify(route.geometry, 0.25) for route in routes]
    for index, route in enumerate(simplified):
        for other in simplified[index + 1 :]:
            assert max(route_overlap(route, other), route_overlap(other, route)) < 0.85


@responses.activate
def test_route_fallback_makes_at_most_two_extra_calls(provider):
    fixture = recorded_routes()
    responses.add_callback(
        responses.GET,
        f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:35.000000,-96.000000/json",
        callback=lambda request: (200, {}, json.dumps({"routes": fixture["routes"][:1]})),
        content_type="application/json",
    )
    responses.add_callback(
        responses.GET,
        re.compile(
            re.escape(f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:")
            + r".+/json(?:\?.*)?$"
        ),
        callback=lambda request: (200, {}, json.dumps({"routes": fixture["routes"][:1]})),
        content_type="application/json",
    )

    routes = provider.get_routes(ORIGIN, DESTINATION)

    assert len(responses.calls) == 3
    assert routes


@responses.activate
@responses.activate
def test_429_then_200_retries(monkeypatch, provider):
    url = f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:35.000000,-96.000000/json"
    responses.add(responses.GET, url, status=429, json={"error": "Too many"})
    responses.add(responses.GET, url, status=200, json=recorded_routes())
    monkeypatch.setattr("api.services.providers.http.time.sleep", lambda seconds: None)

    routes = provider.get_routes(ORIGIN, DESTINATION)

    assert routes and len(responses.calls) == 2


@responses.activate
def test_429_three_times_fails(provider):
    url = f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:35.000000,-96.000000/json"
    for _ in range(3):
        responses.add(responses.GET, url, status=429, json={"error": "Too many"})

    with pytest.raises(ProviderError):
        provider.get_routes(ORIGIN, DESTINATION)


@responses.activate
def test_timeout_is_provider_error(provider):
    url = f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:35.000000,-96.000000/json"
    for _ in range(3):
        responses.add(responses.GET, url, body=requests.Timeout("slow"))

    with pytest.raises(ProviderError, match="Could not reach"):
        provider.get_routes(ORIGIN, DESTINATION)


@responses.activate
def test_malformed_json_is_provider_error(provider):
    url = f"{BASE}/routing/1/calculateRoute/32.000000,-96.000000:35.000000,-96.000000/json"
    responses.add(responses.GET, url, body="<html>not json", status=200, content_type="text/html")

    with pytest.raises(ProviderError, match="could not read"):
        provider.get_routes(ORIGIN, DESTINATION)


@responses.activate
def test_ocean_origin_maps_to_user_route_error(provider):
    url = f"{BASE}/routing/1/calculateRoute/33.000000,-72.000000:35.000000,-96.000000/json"
    responses.add(responses.GET, url, status=400, json={"error": "MAP_MATCHING_FAILURE ocean point"})

    with pytest.raises(Exception) as exc_info:
        provider.get_routes((33.0, -72.0), DESTINATION)

    assert exc_info.type.__name__ == "RouteNotFound"


def test_same_point_is_rejected_before_network(provider):
    with pytest.raises(Exception) as exc_info:
        provider.get_routes(ORIGIN, ORIGIN)
    assert exc_info.type.__name__ == "RouteNotFound"


@responses.activate
def test_invalid_key_fails_without_exposing_provider_body(provider):
    responses.add(
        responses.GET,
        f"{BASE}/search/2/geocode/Dallas.json",
        status=401,
        json={"error": "Invalid key"},
    )

    with pytest.raises(ProviderError) as exc_info:
        provider.geocode("Dallas")

    assert "Invalid key" not in str(exc_info.value)
    assert exc_info.value.detail == "Invalid key"