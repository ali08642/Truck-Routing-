from datetime import datetime, timezone

import pytest

from api.services.time_utils import InvalidDepartureTime, resolve_departure, timezone_name


def test_naive_departure_is_resolved_in_origin_timezone():
    local = datetime(2026, 12, 3, 12, 0)
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)

    result = resolve_departure(local, "America/Chicago", now=now)

    assert result == datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)


def test_nonexistent_dst_local_time_is_rejected():
    with pytest.raises(InvalidDepartureTime, match="does not exist"):
        resolve_departure(
            datetime(2026, 3, 8, 2, 30),
            "America/Chicago",
            now=datetime(2026, 3, 7, tzinfo=timezone.utc),
        )


def test_ambiguous_dst_local_time_uses_first_occurrence():
    result = resolve_departure(
        datetime(2026, 11, 1, 1, 30),
        "America/Chicago",
        now=datetime(2026, 10, 31, tzinfo=timezone.utc),
    )
    assert result == datetime(2026, 11, 1, 6, 30, tzinfo=timezone.utc)


def test_offset_aware_departure_is_trusted():
    departure = datetime.fromisoformat("2026-11-01T01:30:00-06:00")
    result = resolve_departure(
        departure,
        "America/Chicago",
        now=datetime(2026, 10, 31, tzinfo=timezone.utc),
    )
    assert result == datetime(2026, 11, 1, 7, 30, tzinfo=timezone.utc)


def test_departure_window_edges_are_accepted():
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    resolve_departure(datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc), "UTC", now=now)
    resolve_departure(datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc), "UTC", now=now)


def test_departure_before_or_after_window_is_rejected():
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    with pytest.raises(InvalidDepartureTime):
        resolve_departure(datetime(2026, 12, 2, 10, 59, tzinfo=timezone.utc), "UTC", now=now)
    with pytest.raises(InvalidDepartureTime):
        resolve_departure(datetime(2026, 12, 12, 12, 1, tzinfo=timezone.utc), "UTC", now=now)


def test_timezone_name_falls_back_to_origin_when_lookup_returns_none(monkeypatch):
    monkeypatch.setattr("api.services.time_utils._zone_for_rounded_point", lambda lat, lon: None)
    assert timezone_name(0, 0, "UTC") == "UTC"


def test_origin_timezone_is_found_from_coordinates():
    assert timezone_name(33.749, -84.388) == "America/New_York"


def test_fallback_zone_works_without_timezonefinder(monkeypatch):
    monkeypatch.setattr("api.services.time_utils._finder", lambda: None)
    assert timezone_name(33.749, -84.388) == "America/New_York"