"""Configurable anonymous request throttles for the public API."""

import logging

from django.conf import settings
from rest_framework.exceptions import Throttled
from rest_framework.throttling import AnonRateThrottle

logger = logging.getLogger(__name__)


class PerMinuteThrottle(AnonRateThrottle):
    scope = "api_per_minute"

    def get_rate(self):
        return settings.API_THROTTLE_PER_MINUTE


class PerHourThrottle(AnonRateThrottle):
    scope = "api_per_hour"

    def get_rate(self):
        return settings.API_THROTTLE_PER_HOUR


class ConfigurableThrottleMixin:
    def get_throttles(self):
        if not settings.API_THROTTLING_ENABLED:
            return []
        return [PerMinuteThrottle(), PerHourThrottle()]

    def check_throttles(self, request):
        if not settings.API_THROTTLING_ENABLED:
            return
        try:
            return super().check_throttles(request)
        except Throttled:
            raise
        except Exception as exc:
            logger.warning("API throttle cache failed (%s); allowing request.", type(exc).__name__)