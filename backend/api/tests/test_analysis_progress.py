import pytest

from datetime import datetime, timedelta, timezone

import pytest

from api.services.analysis import _elapsed_hours, analyze_trip
from api.services.providers.base import (
    GeocodedLocation,
    InvalidTripRequest,
    Providers,
    RawRoute,
    RouteProgress,
)


def test_checkpoint_eta_interpolates_provider_variable_speed_progress():
    route = RawRoute(
        "A",
        [(32.0, -96.0), (33.0, -96.0)],
        100.0,
        10.0,
        [RouteProgress(0, 0), RouteProgress(50, 3), RouteProgress(100, 10)],
    )

    assert _elapsed_hours(route, mile=25, sampled_length=100) == pytest.approx(1.5)


def test_slow_first_segment_eta_is_later_than_proportional():
    route = RawRoute(
        "A",
        [(32.0, -96.0), (33.0, -96.0)],
        100.0,
        10.0,
        [RouteProgress(0, 0), RouteProgress(50, 5), RouteProgress(100, 10)],
    )
    fast_mile = 25
    assert _elapsed_hours(route, fast_mile, 100) == 2.5

    slow_route = RawRoute(
        "A",
        [(32.0, -96.0), (33.0, -96.0)],
        100.0,
        10.0,
        [RouteProgress(0, 0), RouteProgress(50, 7), RouteProgress(100, 10)],
    )
    assert _elapsed_hours(slow_route, fast_mile, 100) > fast_mile / 100 * 10


def test_checkpoint_eta_first_last_and_monotonicity():
    route = RawRoute(
        "A",
        [(32.0, -96.0), (33.0, -96.0)],
        100.0,
        10.0,
        [RouteProgress(0, 0), RouteProgress(25, 3), RouteProgress(50, 5), RouteProgress(75, 7), RouteProgress(100, 10)],
    )
    miles = [0, 25, 50, 75, 100]
    elapsed = [_elapsed_hours(route, mile, 100) for mile in miles]
    assert elapsed[0] == 0
    assert elapsed[-1] == pytest.approx(10)
    assert elapsed == sorted(elapsed)


def test_duplicate_progress_distance_falls_back_without_division_by_zero():
    route = RawRoute(
        "A",
        [(32.0, -96.0), (33.0, -96.0)],
        100.0,
        10.0,
        [RouteProgress(0, 0), RouteProgress(50, 5), RouteProgress(50, 6), RouteProgress(100, 10)],
    )
    assert _elapsed_hours(route, 25, 100) == pytest.approx(2.5)


def test_checkpoint_eta_falls_back_to_proportional_time_without_progress():
    route = RawRoute("A", [(32.0, -96.0), (33.0, -96.0)], 100.0, 10.0)

    assert _elapsed_hours(route, mile=25, sampled_length=100) == pytest.approx(2.5)


def test_trip_is_rejected_if_a_checkpoint_exceeds_forecast_horizon():
    class Geocoder:
        def geocode(self, query):
            lat = 32 if query == "Origin" else 32.5
            return GeocodedLocation(lat, -96, query)

    class Router:
        def get_routes(self, origin, destination, departure_time=None):
            return [RawRoute("A", [(32, -96), (32.5, -96)], 35, 500)]

    class Weather:
        def get_weather(self, requests):
            raise AssertionError("weather must not be requested beyond the forecast horizon")

    providers = Providers(Geocoder(), Router(), Weather())
    departure = datetime.now(timezone.utc) + timedelta(days=1)

    with pytest.raises(InvalidTripRequest, match="beyond the available weather forecast"):
        analyze_trip(
            origin="Origin",
            destination="Destination",
            departure=departure,
            load_lb=40000,
            providers=providers,
        )