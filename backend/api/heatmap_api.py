"""Serializer and view for POST /api/weather/heatmap/."""

from datetime import datetime, timedelta, timezone
import logging
from math import isfinite

from django.conf import settings
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import MAX_LOAD_LB, DepartureDateTimeField
from .services.heatmap import MAX_HOURS, build_heatmap
from .services.providers import get_providers
from .services.providers.base import InvalidTripRequest, ProviderError
from .services.providers.http import UpstreamRateLimitError, redact_sensitive
from .services.time_utils import InvalidDepartureTime, resolve_departure, timezone_name
from .throttling import ConfigurableThrottleMixin

logger = logging.getLogger(__name__)


class RoutePointField(serializers.ListField):
    def __init__(self, **kwargs):
        super().__init__(child=serializers.FloatField(), min_length=2, max_length=2, **kwargs)


class RouteGeometryField(serializers.ListField):
    def __init__(self, **kwargs):
        super().__init__(child=RoutePointField(), min_length=2, max_length=2000, **kwargs)


class HeatmapRequestSerializer(serializers.Serializer):
    routes = serializers.ListField(child=RouteGeometryField(), min_length=1, max_length=3)
    departure_time = DepartureDateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)

    def validate_routes(self, routes):
        points = [point for route in routes for point in route]
        for lat, lon in points:
            if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                raise serializers.ValidationError("Route geometry contains invalid coordinates.")
        if max(point[0] for point in points) - min(point[0] for point in points) > 60:
            raise serializers.ValidationError("Route geometry spans too much latitude for a heatmap.")
        if max(point[1] for point in points) - min(point[1] for point in points) > 160:
            raise serializers.ValidationError("Route geometry spans too much longitude for a heatmap.")
        return routes


class HeatmapView(ConfigurableThrottleMixin, APIView):
    def post(self, request):
        serializer = HeatmapRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            first_lat, first_lon = d["routes"][0][0]
            origin_tz = timezone_name(first_lat, first_lon) or "UTC"
            departure = resolve_departure(
                d["departure_time"],
                origin_tz,
                max_lead_days=settings.MAX_DEPARTURE_LEAD_DAYS,
            )
            forecast_end = datetime.now(timezone.utc) + timedelta(hours=settings.MAX_FORECAST_HOURS)
            if departure + timedelta(hours=MAX_HOURS) > forecast_end:
                raise InvalidTripRequest(
                    "The 48-hour heatmap would extend beyond the available weather forecast. Choose an earlier departure."
                )
            result = build_heatmap(
                routes=d["routes"],
                departure=departure,
                load_lb=d["load_lb"],
                weather_provider=get_providers().weather,
            )
        except (InvalidDepartureTime, InvalidTripRequest) as exc:
            return Response({"detail": str(exc)}, status=400)
        except UpstreamRateLimitError as exc:
            logger.warning(
                "Weather heatmap provider rate-limited: %s",
                redact_sensitive(exc.detail or str(exc)),
            )
            return Response(
                {"detail": "A live provider is temporarily rate-limited. Please try again later."},
                status=503,
            )
        except ProviderError as exc:
            logger.warning(
                "Weather heatmap upstream failure: %s",
                redact_sensitive(exc.detail or str(exc)),
            )
            return Response({"detail": "Weather heatmap is temporarily unavailable."}, status=502)
        return Response(result)
