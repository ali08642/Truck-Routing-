"""Interfaces for the outside world (geocoding, routing, weather).

The pipeline only talks to these, so real APIs and fakes are interchangeable.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

LatLon = tuple[float, float]


class ProviderError(Exception):
    """An upstream service failed or returned something unusable."""

    def __init__(self, message: str, *, detail: str | None = None):
        super().__init__(message)
        self.detail = detail


class LocationNotFound(ProviderError):
    """The user's origin/destination could not be geocoded."""


class RouteNotFound(ProviderError):
    """No drivable route exists between the two places (a user-facing problem)."""


class InvalidTripRequest(Exception):
    """A validly parsed request cannot be analyzed under current trip constraints."""


@dataclass(frozen=True)
class GeocodedLocation:
    lat: float
    lon: float
    resolved_address: str

    @property
    def coordinates(self) -> LatLon:
        return (self.lat, self.lon)


@dataclass(frozen=True)
class RouteProgress:
    distance_miles: float
    time_hours: float


@dataclass(frozen=True)
class RawRoute:
    route_id: str
    geometry: list[LatLon]  # decoded polyline
    distance_miles: float
    duration_hours: float
    progress: list[RouteProgress] | None = None


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


class GeocodingProvider(Protocol):
    def geocode(self, query: str) -> GeocodedLocation: ...


class RoutingProvider(Protocol):
    def get_routes(
        self, origin: LatLon, destination: LatLon, departure_time: datetime | None = None
    ) -> list[RawRoute]:
        """Up to 3 alternative routes."""
        ...


class WeatherProvider(Protocol):
    def get_weather(self, requests: list[tuple[float, float, datetime]]) -> list[Weather]:
        """One Weather per (lat, lon, hour) request, same order. Batched on purpose."""
        ...


@dataclass(frozen=True)
class Providers:
    geocoder: GeocodingProvider
    router: RoutingProvider
    weather: WeatherProvider
