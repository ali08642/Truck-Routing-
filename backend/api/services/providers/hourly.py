"""Shared location/hour cache and request semantics for hourly weather providers."""

import logging
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta, timezone

import requests
from django.core.cache import cache as default_cache

from .base import ProviderError, Weather

CACHE_TTL_SECONDS = 30 * 60
GRID_DECIMALS = 2
logger = logging.getLogger(__name__)


def _chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


class HourlyWeatherProvider(ABC):
    FETCH_CHUNK_SIZE = 100
    CACHE_PREFIX = "wx:"

    def __init__(self, *, session=None, cache=None):
        self.session = session or requests.Session()
        self.cache = cache or default_cache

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

    @classmethod
    def _key(cls, grid: tuple[float, float], hour: datetime) -> str:
        return f"{cls.CACHE_PREFIX}{grid[0]:.2f}:{grid[1]:.2f}:{hour:%Y%m%dT%H}"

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
            for chunk in _chunks(missing_grids, self.FETCH_CHUNK_SIZE):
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

    @abstractmethod
    def _fetch(
        self, grids: list[tuple[float, float]], start: date, end: date
    ) -> dict[str, Weather]:
        """Fetch hourly weather for the supplied rounded grid locations."""
        raise NotImplementedError
