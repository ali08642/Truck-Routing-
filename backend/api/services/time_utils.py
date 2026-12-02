"""Resolve origin-local departure input and route-point time zones."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

try:
    from timezonefinder import TimezoneFinder
except (ImportError, ModuleNotFoundError):
    TimezoneFinder = None


class InvalidDepartureTime(ValueError):
    pass


@lru_cache(maxsize=1)
def _finder():
    if TimezoneFinder is None:
        return None
    try:
        return TimezoneFinder(in_memory=True)
    except Exception:
        return None


def _fallback_us_zone(lat: float, lon: float) -> str | None:
    if not (24 <= lat <= 50 and -125 <= lon <= -66):
        return None
    if lon >= -84:
        if lat >= 42:
            return "America/New_York"
        return "America/Chicago"
    if lon >= -102:
        return "America/Chicago"
    if lon >= -115:
        return "America/Denver"
    if lon >= -125:
        if lat >= 42:
            return "America/Los_Angeles"
        return "America/Los_Angeles"
    return None


@lru_cache(maxsize=8192)
def _zone_for_rounded_point(lat: float, lon: float) -> str | None:
    finder = _finder()
    if finder is not None:
        try:
            zone = finder.timezone_at(lat=lat, lng=lon)
            if zone:
                return zone
        except Exception:
            pass
    return _fallback_us_zone(lat, lon)


def timezone_name(lat: float, lon: float, fallback: str | None = None) -> str | None:
    zone = _zone_for_rounded_point(round(lat, 3), round(lon, 3))
    return zone or fallback


def resolve_departure(
    departure: datetime,
    origin_tz: str,
    *,
    now: datetime | None = None,
    max_lead_days: int = 10,
) -> datetime:
    """Return UTC. Naive inputs mean origin-local time; DST overlaps choose fold 0."""
    zone = ZoneInfo(origin_tz)
    if departure.tzinfo is None or departure.utcoffset() is None:
        localized = departure.replace(tzinfo=zone, fold=0)
        round_trip = localized.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if round_trip != departure:
            raise InvalidDepartureTime(
                f"That local departure time does not exist in {origin_tz} because of a clock change."
            )
        resolved = localized
    else:
        resolved = departure

    departure_utc = resolved.astimezone(timezone.utc)
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if departure_utc < current - timedelta(hours=1):
        raise InvalidDepartureTime("Departure must be within the last hour or in the future.")
    if departure_utc > current + timedelta(days=max_lead_days):
        raise InvalidDepartureTime(
            f"Departure must be within the next {max_lead_days} days."
        )
    return departure_utc