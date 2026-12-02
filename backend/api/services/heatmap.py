"""Risk-only heatmap frames over a bounded grid around returned route geometry."""

from datetime import datetime, timedelta, timezone

from routing_core.heatmap import build_grid
from routing_core.risk import assess_weather

from .providers.base import ProviderError, Weather

MAX_HOURS = 48


def build_heatmap(
    *,
    routes: list[list[tuple[float, float]]],
    departure: datetime,
    load_lb: float,
    weather_provider,
) -> dict:
    if departure.tzinfo is None or departure.utcoffset() is None:
        raise ValueError("Heatmap departure must be timezone-aware.")
    grid = build_grid(routes)
    start = departure.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    frames = [start + timedelta(hours=h) for h in range(MAX_HOURS + 1)]

    # One batched call for every (cell, hour); the provider dedupes places and caches.
    requests = [(lat, lon, when) for when in frames for lat, lon in grid.cells]
    results: list[Weather] = weather_provider.get_weather(requests)
    if len(results) != len(requests):
        raise ProviderError("Weather service returned an incomplete response.")

    n = len(grid.cells)
    risk = []
    for f in range(len(frames)):
        chunk = results[f * n : (f + 1) * n]
        risk.append([int(assess_weather(w.wind_mph, w.rain_in_hr, w.snow_in_hr, load_lb).level) for w in chunk])

    return {
        "start_time": start.isoformat().replace("+00:00", "Z"),
        "hours": MAX_HOURS,
        "cell_size": {"lat": round(grid.lat_step, 4), "lon": round(grid.lon_step, 4)},
        "cells": [[round(lat, 4), round(lon, 4)] for lat, lon in grid.cells],
        "risk": risk,
    }
