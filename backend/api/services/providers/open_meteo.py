"""Open-Meteo hourly forecasts, batched and cached by rounded location/hour."""

import logging
from datetime import datetime, timedelta, timezone
from math import isfinite

import requests
from django.core.cache import cache as default_cache

from .base import ProviderError, Weather
from .http import UpstreamHTTPError, request_json

HOURLY_VARIABLES = "wind_speed_10m,rain,showers,snowfall"
CHUNK_SIZE = 100
CACHE_TTL_SECONDS = 30 * 60
GRID_DECIMALS = 2
logger = logging.getLogger(__name__)


def _chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


class OpenMeteoWeather:
    def __init__(self, base_url: str = "https://api.open-meteo.com/v1/forecast", session=None, cache=None):
        self.base_url = base_url
        self.session = session or requests.Session()
        self.cache = cache or default_cache

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def _grid(lat: float, lon: float) -> tuple[float, float]:
        return (round(lat, GRID_DECIMALS), round(lon, GRID_DECIMALS))

    @staticmethod
    def _hour(when: datetime) -> datetime:
        return when.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)

    @classmethod
    def _precipitation_hour(cls, when: datetime) -> datetime:
        floor = cls._hour(when)
        return floor if when.astimezone(timezone.utc) == floor else floor + timedelta(hours=1)

    @staticmethod
    def _key(grid: tuple[float, float], hour: datetime) -> str:
        return f"wx:{grid[0]:.2f}:{grid[1]:.2f}:{hour:%Y%m%dT%H}"

    # -- public -----------------------------------------------------------
    def get_weather(self, requests: list[tuple[float, float, datetime]]) -> list[Weather]:
        if not requests:
            return []

        wanted = []
        keys = set()
        for lat, lon, when in requests:
            if when.tzinfo is None or when.utcoffset() is None:
                raise ProviderError("Weather requests require timezone-aware timestamps.")
            grid = self._grid(lat, lon)
            wind_hour = self._hour(when)
            precipitation_hour = self._precipitation_hour(when)
            wanted.append((grid, wind_hour, precipitation_hour))
            keys.add(self._key(grid, wind_hour))
            keys.add(self._key(grid, precipitation_hour))

        cached = self._cache_get_many(keys)
        missing_keys = keys.difference(cached)
        if missing_keys:
            missing_grids = sorted(
                {
                    (float(parts[1]), float(parts[2]))
                    for key in missing_keys
                    if len(parts := key.split(":")) == 4
                }
            )
            missing_hours = [
                datetime.strptime(key.split(":")[-1], "%Y%m%dT%H").replace(tzinfo=timezone.utc)
                for key in missing_keys
            ]
            fresh: dict[str, Weather] = {}
            start = min(missing_hours).date()
            end = max(missing_hours).date()
            for chunk in _chunks(missing_grids, CHUNK_SIZE):
                fresh.update(self._fetch(chunk, start, end))
            self._cache_set_many(fresh)
            cached.update(fresh)

        results = []
        for grid, wind_hour, precipitation_hour in wanted:
            wind = cached.get(self._key(grid, wind_hour))
            precipitation = cached.get(self._key(grid, precipitation_hour))
            if wind is None or precipitation is None:
                missing = wind_hour if wind is None else precipitation_hour
                raise ProviderError(
                    f"No forecast available for {grid[0]}, {grid[1]} at {missing:%Y-%m-%d %H:00} UTC."
                )
            results.append(
                Weather(
                    wind_mph=wind.wind_mph,
                    rain_in_hr=precipitation.rain_in_hr,
                    snow_in_hr=precipitation.snow_in_hr,
                )
            )
        return results

    def _cache_get_many(self, keys: set[str]) -> dict[str, Weather]:
        try:
            return self.cache.get_many(keys)
        except Exception as exc:
            logger.warning("Weather cache read failed (%s); fetching upstream.", type(exc).__name__)
            return {}

    def _cache_set_many(self, values: dict[str, Weather]) -> None:
        try:
            self.cache.set_many(values, CACHE_TTL_SECONDS)
        except Exception as exc:
            logger.warning("Weather cache write failed (%s); returning upstream data.", type(exc).__name__)

    # -- one HTTP call ------------------------------------------------------
    def _fetch(self, grids: list[tuple[float, float]], start, end) -> dict[str, Weather]:
        params = {
            "latitude": ",".join(f"{g[0]:.2f}" for g in grids),
            "longitude": ",".join(f"{g[1]:.2f}" for g in grids),
            "hourly": HOURLY_VARIABLES,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        try:
            data = request_json(self.session, "GET", self.base_url, params=params, timeout=30)
        except UpstreamHTTPError as exc:
            raise ProviderError(f"Weather service error: {exc.detail}") from exc

        if isinstance(data, dict):  # a single location comes back as an object, not a list
            data = [data]
        if not isinstance(data, list) or len(data) != len(grids) or any(
            not isinstance(location, dict) for location in data
        ):
            raise ProviderError("Weather service returned an incomplete response.")

        out: dict[str, Weather] = {}
        for grid, location in zip(grids, data):
            hourly = location.get("hourly") or {}
            try:
                times = hourly["time"]
                winds, rains = hourly["wind_speed_10m"], hourly["rain"]
                showers, snows = hourly["showers"], hourly["snowfall"]
            except KeyError as exc:
                raise ProviderError("Weather service response was missing data.") from exc
            arrays = (winds, rains, showers, snows)
            if not isinstance(times, list) or not times or any(
                not isinstance(values, list) or len(values) != len(times) for values in arrays
            ):
                raise ProviderError("Weather service returned incomplete hourly arrays.")
            for i, stamp in enumerate(times):
                try:
                    hour = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ProviderError("Weather service returned an invalid hourly timestamp.") from exc
                if hour.tzinfo is None or hour.utcoffset() is None:
                    hour = hour.replace(tzinfo=timezone.utc)
                else:
                    hour = hour.astimezone(timezone.utc)
                values = tuple(array[i] for array in arrays)
                if any(value is None or not isinstance(value, (int, float)) or not isfinite(value) for value in values):
                    raise ProviderError("Weather service returned missing or invalid values.")
                out[self._key(grid, hour)] = Weather(
                    wind_mph=round(values[0], 1),
                    rain_in_hr=round(values[1] + values[2], 3),
                    snow_in_hr=round(values[3], 3),
                )
        return out
