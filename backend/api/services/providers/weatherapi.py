"""WeatherAPI.com hourly forecasts, cached by rounded location and UTC hour."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from math import isfinite
from threading import Lock
from time import monotonic, sleep

import requests

from .base import ProviderError, Weather
from .hourly import HourlyWeatherProvider
from .http import request_json

FORECAST_DAYS = 3
MAX_CONCURRENT_REQUESTS = 5
REQUEST_INTERVAL_SECONDS = 1 / 9
CENTIMETERS_PER_INCH = 2.54
_request_rate_lock = Lock()
_next_request_at = 0.0


class WeatherApiWeather(HourlyWeatherProvider):
    CACHE_PREFIX = "weatherapi:"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.weatherapi.com/v1",
        session=None,
        cache=None,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._provided_session = session
        super().__init__(session=session, cache=cache)

    def _fetch(
        self, grids: list[tuple[float, float]], _start: date, _end: date
    ) -> dict[str, Weather]:
        results: dict[str, Weather] = {}
        max_workers = 1 if self._provided_session is not None else MAX_CONCURRENT_REQUESTS
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for location_results in executor.map(self._fetch_location, grids):
                results.update(location_results)
        return results

    def _fetch_location(self, grid: tuple[float, float]) -> dict[str, Weather]:
        global _next_request_at
        with _request_rate_lock:
            now = monotonic()
            request_at = max(now, _next_request_at)
            _next_request_at = request_at + REQUEST_INTERVAL_SECONDS
        if request_at > now:
            sleep(request_at - now)

        if self._provided_session is None:
            with requests.Session() as session:
                return self._request_location(session, grid)
        return self._request_location(self._provided_session, grid)

    def _request_location(self, session, grid: tuple[float, float]) -> dict[str, Weather]:
        lat, lon = grid
        data = request_json(
            session,
            "GET",
            f"{self.base_url}/forecast.json",
            params={
                "key": self.api_key,
                "q": f"{lat:.2f},{lon:.2f}",
                "days": FORECAST_DAYS,
                "aqi": "no",
                "alerts": "no",
            },
            timeout=15,
        )
        return self._parse_forecast(grid, data)

    def _parse_forecast(
        self, grid: tuple[float, float], data: object
    ) -> dict[str, Weather]:
        if not isinstance(data, dict):
            raise ProviderError("Weather service returned an incomplete response.")
        forecast = data.get("forecast")
        days = forecast.get("forecastday") if isinstance(forecast, dict) else None
        if not isinstance(days, list) or not days:
            raise ProviderError("Weather service returned an incomplete forecast.")

        results: dict[str, Weather] = {}
        for day in days:
            hours = day.get("hour") if isinstance(day, dict) else None
            if not isinstance(hours, list):
                raise ProviderError("Weather service returned incomplete hourly data.")
            for entry in hours:
                results.update(self._parse_hour(grid, entry))
        if not results:
            raise ProviderError("Weather service returned an empty hourly forecast.")
        return results

    def _parse_hour(self, grid: tuple[float, float], entry: object) -> dict[str, Weather]:
        if not isinstance(entry, dict):
            raise ProviderError("Weather service returned an invalid hourly entry.")

        epoch = entry.get("time_epoch")
        wind = entry.get("wind_mph")
        precipitation = entry.get("precip_in")
        snowfall_cm = entry.get("snow_cm")
        will_it_rain = entry.get("will_it_rain")
        numeric_values = (epoch, wind, precipitation, snowfall_cm)
        if (
            any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                for value in numeric_values
            )
            or not isinstance(will_it_rain, int)
            or isinstance(will_it_rain, bool)
            or will_it_rain not in (0, 1)
            or min(wind, precipitation, snowfall_cm) < 0
        ):
            raise ProviderError("Weather service returned missing or invalid hourly values.")

        try:
            hour = datetime.fromtimestamp(epoch, timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise ProviderError("Weather service returned an invalid hourly timestamp.") from exc

        return {
            self._key(grid, hour): Weather(
                wind_mph=round(wind, 1),
                rain_in_hr=round(precipitation, 3) if will_it_rain else 0.0,
                snow_in_hr=round(snowfall_cm / CENTIMETERS_PER_INCH, 3),
            )
        }
