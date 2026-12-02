import pytest

from api.services.providers.base import GeocodedLocation, LocationNotFound
from api.services.providers.cached import GEOCODE_CACHE_TTL_SECONDS, CachedGeocoder


class MemoryCache:
    def __init__(self):
        self.values = {}
        self.ttls = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, timeout):
        self.values[key] = value
        self.ttls[key] = timeout


class FailingCache:
    def get(self, key):
        raise RuntimeError("cache offline")

    def set(self, key, value, timeout):
        raise RuntimeError("cache offline")


class CountingGeocoder:
    def __init__(self):
        self.calls = 0

    def geocode(self, query):
        self.calls += 1
        return GeocodedLocation(32.0, -96.0, "Dallas, TX")


def test_successful_geocoding_is_cached_for_24_hours():
    cache = MemoryCache()
    provider = CountingGeocoder()
    geocoder = CachedGeocoder(provider, namespace="tomtom-US", cache=cache)

    assert geocoder.geocode("Dallas, TX") == geocoder.geocode(" dallas, tx ")

    assert provider.calls == 1
    assert list(cache.ttls.values()) == [GEOCODE_CACHE_TTL_SECONDS]
    assert "dallas" not in next(iter(cache.values))


def test_cache_failures_never_fail_geocoding():
    provider = CountingGeocoder()
    geocoder = CachedGeocoder(provider, cache=FailingCache())

    assert geocoder.geocode("Dallas") == GeocodedLocation(32.0, -96.0, "Dallas, TX")
    assert provider.calls == 1


def test_failed_geocodes_are_not_cached():
    class MissingGeocoder:
        calls = 0

        def geocode(self, query):
            self.calls += 1
            raise LocationNotFound("not found")

    provider = MissingGeocoder()
    geocoder = CachedGeocoder(provider, cache=MemoryCache())
    for _ in range(2):
        with pytest.raises(LocationNotFound):
            geocoder.geocode("Atlantis")
    assert provider.calls == 2