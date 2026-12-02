import json
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import sleep
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from api.services.providers.base import ProviderError
from api.services.providers.weatherapi import WeatherApiWeather

BASE = "https://weatherapi.test/v1"
URL = f"{BASE}/forecast.json"
T = datetime(2026, 11, 10, 14, 0, tzinfo=timezone.utc)


def hourly(when, *, wind=30, precipitation=0.1, snow=0.0, will_it_rain=1):
    return {
        "time_epoch": int(when.timestamp()),
        "wind_mph": wind,
        "precip_in": precipitation,
        "snow_cm": snow,
        "will_it_rain": will_it_rain,
    }


def payload(hours):
    return {"forecast": {"forecastday": [{"hour": hours}]}}


@pytest.fixture
def wx():
    return WeatherApiWeather("test-api-key", base_url=BASE)


def query_of(call):
    return parse_qs(urlparse(call.request.url).query)


@responses.activate
def test_requests_three_day_hourly_forecast_and_converts_weather_units(wx):
    responses.add(
        responses.GET,
        URL,
        json=payload(
            [
                hourly(T, wind=32.46, precipitation=0.125, snow=2.54),
                hourly(T + timedelta(hours=1), wind=25, precipitation=0.1, snow=2.54),
            ]
        ),
    )

    (weather,) = wx.get_weather([(32.123, -96.456, T)])

    assert weather.wind_mph == 32.5
    assert weather.rain_in_hr == 0.125
    assert weather.snow_in_hr == 1.0
    query = query_of(responses.calls[0])
    assert query["key"] == ["test-api-key"]
    assert query["q"] == ["32.12,-96.46"]
    assert query["days"] == ["3"]
    assert query["aqi"] == ["no"] and query["alerts"] == ["no"]


@responses.activate
def test_wind_uses_floor_hour_precipitation_uses_ending_hour(wx):
    responses.add(
        responses.GET,
        URL,
        json=payload(
            [
                hourly(T, wind=28, precipitation=0.02, snow=0.0),
                hourly(T + timedelta(hours=1), wind=40, precipitation=0.3, snow=5.08),
            ]
        ),
    )

    (weather,) = wx.get_weather(
        [(32.0, -96.0, T + timedelta(minutes=10))]
    )

    assert weather.wind_mph == 28
    assert weather.rain_in_hr == 0.3
    assert weather.snow_in_hr == 2.0


@responses.activate
def test_snow_only_precipitation_is_not_counted_as_rain(wx):
    responses.add(
        responses.GET,
        URL,
        json=payload([hourly(T, precipitation=0.2, snow=2.54, will_it_rain=0)]),
    )

    (weather,) = wx.get_weather([(32.0, -96.0, T)])

    assert weather.rain_in_hr == 0
    assert weather.snow_in_hr == 1.0


@responses.activate
def test_duplicate_rounded_locations_and_hours_use_one_cached_request(wx):
    hours = [hourly(T + timedelta(hours=i)) for i in range(3)]
    responses.add(responses.GET, URL, json=payload(hours))

    result = wx.get_weather(
        [
            (32.001, -96.001, T),
            (32.004, -96.004, T + timedelta(hours=1)),
        ]
    )

    assert len(result) == 2
    assert len(responses.calls) == 1


@responses.activate
def test_distinct_locations_use_one_request_each(wx):
    responses.add(responses.GET, URL, json=payload([hourly(T)]))
    responses.add(responses.GET, URL, json=payload([hourly(T, wind=45)]))

    weather = wx.get_weather([(32.0, -96.0, T), (33.0, -97.0, T)])

    assert [item.wind_mph for item in weather] == [30, 45]
    assert len(responses.calls) == 2


@responses.activate
def test_distinct_locations_are_fetched_concurrently(wx):
    state = {"active": 0, "max_active": 0}
    lock = Lock()

    def reply(_request):
        with lock:
            state["active"] += 1
            state["max_active"] = max(state["max_active"], state["active"])
        sleep(0.25)
        with lock:
            state["active"] -= 1
        return 200, {}, json.dumps(payload([hourly(T)]))

    responses.add_callback(responses.GET, URL, callback=reply)
    weather = wx.get_weather(
        [
            (32.0, -96.0, T),
            (33.0, -97.0, T),
            (34.0, -98.0, T),
        ]
    )

    assert len(weather) == 3
    assert state["max_active"] > 1


def test_weatherapi_cache_namespace_is_distinct_from_open_meteo():
    from api.services.providers.open_meteo import OpenMeteoWeather

    grid = (32.0, -96.0)
    hour = T

    assert WeatherApiWeather._key(grid, hour) != OpenMeteoWeather._key(grid, hour)


@responses.activate
def test_missing_forecast_hour_is_an_error(wx):
    responses.add(responses.GET, URL, json=payload([hourly(T)]))

    with pytest.raises(ProviderError, match="No forecast available"):
        wx.get_weather([(32.0, -96.0, T + timedelta(hours=1))])


@responses.activate
def test_missing_weather_values_are_an_error(wx):
    bad_hour = hourly(T)
    bad_hour["wind_mph"] = None
    responses.add(responses.GET, URL, json=payload([bad_hour]))

    with pytest.raises(ProviderError, match="missing or invalid"):
        wx.get_weather([(32.0, -96.0, T)])


@responses.activate
def test_weatherapi_error_is_reported_without_requesting_more_locations(wx):
    responses.add(
        responses.GET,
        URL,
        status=403,
        json={"error": {"code": 2006, "message": "API key is invalid."}},
    )

    with pytest.raises(ProviderError, match="API key is invalid"):
        wx.get_weather([(32.0, -96.0, T)])

    assert len(responses.calls) == 1
