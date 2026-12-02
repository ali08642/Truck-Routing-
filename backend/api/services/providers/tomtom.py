"""TomTom geocoding and truck-route adapter."""

from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from urllib.parse import quote

import requests

from routing_core.geo import bearing_degrees, offset_point, route_overlap, simplify
from routing_core.sampling import LatLon, cumulative_miles, haversine_miles, point_at

from .base import (
    GeocodedLocation,
    LocationNotFound,
    ProviderError,
    RawRoute,
    RouteNotFound,
    RouteProgress,
)
from .http import UpstreamHTTPError, request_json

METERS_PER_MILE = 1609.344
OVERLAP_LIMIT = 0.85
OVERLAP_TOLERANCE_MILES = 2.0
MAX_DETOUR_RATIO = 1.4
DETOUR_FRACTION = 0.15
MIN_OFFSET_MILES = 3.0
MAX_OFFSET_MILES = 100.0


class TomTomProvider:
    """Implements both geocoding and truck routing for the provider registry."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.tomtom.com",
        country_set: str = "US",
        session: requests.Session | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.country_set = country_set
        self.session = session or requests.Session()

    def geocode(self, query: str) -> GeocodedLocation:
        direct = self._parse_coordinates(query)
        if direct:
            lat, lon = direct
            return GeocodedLocation(lat, lon, query.strip())

        url = f"{self.base_url}/search/2/geocode/{quote(query.strip(), safe='')}.json"
        params = [
            ("limit", 1),
            ("countrySet", self.country_set),
            ("key", self.api_key),
        ]
        try:
            data = request_json(self.session, "GET", url, params=params, timeout=30)
        except UpstreamHTTPError as exc:
            if exc.status == 401:
                raise ProviderError("Geocoding authentication failed.", detail=exc.detail) from exc
            if exc.status == 404:
                raise LocationNotFound(f"Could not find a location for '{query}'.") from exc
            raise ProviderError("TomTom geocoding failed.", detail=exc.detail) from exc

        results = data.get("results") or []
        if not results:
            raise LocationNotFound(f"Could not find a location for '{query}'.")
        try:
            result = results[0]
            position = result["position"]
            lat, lon = float(position["lat"]), float(position["lon"])
            address = result["address"]["freeformAddress"]
            self._validate_point((lat, lon))
            return GeocodedLocation(lat, lon, str(address))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError("TomTom geocoding returned an unexpected response.") from exc

    def get_routes(
        self, origin: LatLon, destination: LatLon, departure_time: datetime | None = None
    ) -> list[RawRoute]:
        if haversine_miles(origin, destination) < 0.1:
            raise RouteNotFound("Origin and destination are the same or less than 0.1 miles apart.")
        try:
            native = self._request_routes([origin, destination], departure_time, alternatives=True)
        except UpstreamHTTPError as exc:
            detail = exc.detail.upper()
            if exc.status == 400 and ("MAP_MATCHING_FAILURE" in detail or "OCEAN" in detail):
                raise RouteNotFound("No drivable road was found near one of the locations.", detail=exc.detail) from exc
            if exc.status == 401:
                raise ProviderError("Routing service authentication failed.", detail=exc.detail) from exc
            raise ProviderError("TomTom routing failed.", detail=exc.detail) from exc

        if not native:
            raise RouteNotFound("No drivable truck route was found.")

        fastest = min(native, key=lambda route: route.duration_hours)
        kept = self._distinct_candidates(native, fastest)
        if len(kept) < 3:
            for via in self._detour_points(fastest, origin, destination):
                if len(kept) >= 3:
                    break
                try:
                    candidates = self._request_routes(
                        [origin, via, destination], departure_time, alternatives=False
                    )
                except ProviderError:
                    continue
                for candidate in candidates:
                    if len(kept) >= 3:
                        break
                    kept = self._distinct_candidates([*kept, candidate], fastest)

        kept.sort(key=lambda route: route.duration_hours)
        return [
            RawRoute(chr(ord("A") + index), route.geometry, route.distance_miles,
                     route.duration_hours, route.progress)
            for index, route in enumerate(kept[:3])
        ]

    @staticmethod
    def _parse_coordinates(query: str) -> LatLon | None:
        parts = query.strip().split(",")
        if len(parts) != 2:
            return None
        try:
            point = (float(parts[0]), float(parts[1]))
            TomTomProvider._validate_point(point)
            return point
        except ValueError:
            return None

    @staticmethod
    def _validate_point(point: LatLon) -> None:
        lat, lon = point
        if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Coordinates must be finite latitude/longitude values.")

    def _request_routes(
        self, waypoints: list[LatLon], departure_time: datetime | None, *, alternatives: bool
    ) -> list[RawRoute]:
        for point in waypoints:
            self._validate_point(point)
        points = ":".join(f"{lat:.6f},{lon:.6f}" for lat, lon in waypoints)
        url = f"{self.base_url}/routing/1/calculateRoute/{points}/json"
        params: list[tuple[str, str | int]] = [
            ("travelMode", "truck"),
            ("vehicleCommercial", "true"),
            ("routeType", "fastest"),
            ("extendedRouteRepresentation", "distance"),
            ("extendedRouteRepresentation", "travelTime"),
        ]
        if alternatives:
            params.append(("maxAlternatives", 3))
        if departure_time is not None:
            if departure_time.tzinfo is None or departure_time.utcoffset() is None:
                raise ValueError("TomTom departure time must include a timezone offset.")
            params.append(("departAt", departure_time.isoformat()))
        params.append(("key", self.api_key))

        data = request_json(self.session, "GET", url, params=params, timeout=30)
        raw_routes = data.get("routes") or []
        return [self._decode_route(route, index) for index, route in enumerate(raw_routes)]

    @staticmethod
    def _decode_route(data: dict, index: int) -> RawRoute:
        try:
            summary = data["summary"]
            geometry: list[LatLon] = []
            for leg in data["legs"]:
                for point in leg["points"]:
                    coord = (float(point["latitude"]), float(point["longitude"]))
                    TomTomProvider._validate_point(coord)
                    if not geometry or coord != geometry[-1]:
                        geometry.append(coord)

            distance_miles = float(summary["lengthInMeters"]) / METERS_PER_MILE
            duration_hours = float(summary["travelTimeInSeconds"]) / 3600
            if len(geometry) < 2 or not (isfinite(distance_miles) and isfinite(duration_hours)):
                raise ValueError("Invalid route geometry or summary.")
            if distance_miles <= 0 or duration_hours <= 0:
                raise ValueError("Route distance and duration must be positive.")

            progress_data = data.get("progress") or []
            progress = [
                RouteProgress(
                    float(item["distanceInMeters"]) / METERS_PER_MILE,
                    float(item["travelTimeInSeconds"]) / 3600,
                )
                for item in progress_data
            ]
            if progress:
                if any(
                    not (isfinite(point.distance_miles) and isfinite(point.time_hours))
                    or point.distance_miles < 0
                    or point.time_hours < 0
                    for point in progress
                ):
                    raise ValueError("Invalid route progress values.")
                progress.sort(key=lambda point: point.distance_miles)
                if any(
                    later.time_hours < earlier.time_hours
                    for earlier, later in zip(progress, progress[1:])
                ):
                    raise ValueError("Route progress time must be cumulative.")
            else:
                progress = None

            return RawRoute(
                str(index), geometry, distance_miles, duration_hours, progress
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError("TomTom routing returned an unexpected response.") from exc

    @staticmethod
    def _distinct_candidates(routes: list[RawRoute], fastest: RawRoute) -> list[RawRoute]:
        kept: list[RawRoute] = []
        simplified: list[list[LatLon]] = []
        for candidate in sorted(routes, key=lambda route: route.duration_hours):
            if (
                candidate.duration_hours > fastest.duration_hours * MAX_DETOUR_RATIO
                or candidate.distance_miles > fastest.distance_miles * MAX_DETOUR_RATIO
            ):
                continue
            candidate_simple = simplify(candidate.geometry, 0.25)
            if any(
                max(
                    route_overlap(candidate_simple, existing, tol_miles=OVERLAP_TOLERANCE_MILES),
                    route_overlap(existing, candidate_simple, tol_miles=OVERLAP_TOLERANCE_MILES),
                ) >= OVERLAP_LIMIT
                for existing in simplified
            ):
                continue
            kept.append(candidate)
            simplified.append(candidate_simple)
            if len(kept) == 3:
                break
        return kept

    @staticmethod
    def _detour_points(route: RawRoute, origin: LatLon, destination: LatLon) -> list[LatLon]:
        cumulative = cumulative_miles(route.geometry)
        if not cumulative or cumulative[-1] <= 0:
            return []
        midpoint = point_at(route.geometry, cumulative, cumulative[-1] / 2)
        heading = bearing_degrees(origin, destination)
        offset = min(max(DETOUR_FRACTION * route.distance_miles, MIN_OFFSET_MILES), MAX_OFFSET_MILES)
        return [
            offset_point(midpoint, (heading + side) % 360, offset)
            for side in (90, -90)
        ]