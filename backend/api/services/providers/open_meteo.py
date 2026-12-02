"""Open-Meteo hourly forecasts, batched and cached by rounded location/hour."""

from datetime import date, datetime, timezone
from math import isfinite

from .base import ProviderError, Weather
from .hourly import HourlyWeatherProvider
from .http import UpstreamHTTPError, request_json

HOURLY_VARIABLES = "wind_speed_10m,rain,showers,snowfall"
CHUNK_SIZE = 100


class OpenMeteoWeather(HourlyWeatherProvider):
    FETCH_CHUNK_SIZE = CHUNK_SIZE

    def __init__(
        self,
        base_url: str = "https://api.open-meteo.com/v1/forecast",
        proxy_secret: str = "",
        session=None,
        cache=None,
    ):
        self.base_url = base_url
        self.proxy_secret = proxy_secret
        super().__init__(session=session, cache=cache)

    def _fetch(
        self, grids: list[tuple[float, float]], start: date, end: date
    ) -> dict[str, Weather]:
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
            headers = (
                {"Authorization": f"Bearer {self.proxy_secret}"}
                if self.proxy_secret
                else {}
            )
            data = request_json(
                self.session,
                "GET",
                self.base_url,
                params=params,
                timeout=30,
                headers=headers,
            )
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
