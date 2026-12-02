"""Fail-open cache wrapper for successful geocoding results."""

import hashlib
import logging

from django.core.cache import cache as default_cache

from .base import GeocodedLocation, GeocodingProvider

logger = logging.getLogger(__name__)
GEOCODE_CACHE_TTL_SECONDS = 24 * 60 * 60


class CachedGeocoder:
    def __init__(self, provider: GeocodingProvider, *, namespace: str = "", cache=None):
        self.provider = provider
        self.namespace = namespace
        self.cache = cache or default_cache

    def geocode(self, query: str) -> GeocodedLocation:
        normalized = f"{self.namespace}:{query.strip().casefold()}"
        key = "geo:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        try:
            cached = self.cache.get(key)
        except Exception as exc:
            logger.warning("Geocoding cache read failed (%s); querying provider.", type(exc).__name__)
            cached = None
        if isinstance(cached, GeocodedLocation):
            return cached

        result = self.provider.geocode(query)
        try:
            self.cache.set(key, result, GEOCODE_CACHE_TTL_SECONDS)
        except Exception as exc:
            logger.warning("Geocoding cache write failed (%s); returning provider result.", type(exc).__name__)
        return result