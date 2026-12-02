import logging

from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import AnalyzeRequestSerializer
from .services.analysis import analyze_trip
from .services.providers import get_providers
from .services.providers.base import (
    InvalidTripRequest,
    LocationNotFound,
    ProviderError,
    RouteNotFound,
)
from .services.providers.http import UpstreamRateLimitError, redact_sensitive
from .throttling import ConfigurableThrottleMixin

logger = logging.getLogger(__name__)


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})


class AnalyzeView(ConfigurableThrottleMixin, APIView):
    def post(self, request):
        serializer = AnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            result = analyze_trip(
                origin=data["origin"],
                destination=data["destination"],
                departure=data["departure_time"],
                load_lb=data["load_lb"],
                spacing_requested=data["spacing_miles"],
                providers=get_providers(),
            )
        except (LocationNotFound, RouteNotFound) as exc:
            if getattr(exc, "detail", None):
                logger.warning("Route lookup rejected: %s", redact_sensitive(exc.detail))
            message = "No drivable route was found." if isinstance(exc, RouteNotFound) else str(exc)
            return Response({"detail": message}, status=400)
        except InvalidTripRequest as exc:
            return Response({"detail": str(exc)}, status=400)
        except UpstreamRateLimitError as exc:
            logger.warning(
                "Route analysis provider rate-limited: %s",
                redact_sensitive(exc.detail or str(exc)),
            )
            return Response(
                {"detail": "A live provider is temporarily rate-limited. Please try again later."},
                status=503,
            )
        except ProviderError as exc:
            logger.warning(
                "Route analysis upstream failure: %s",
                redact_sensitive(exc.detail or str(exc)),
            )
            return Response({"detail": "Route analysis is temporarily unavailable."}, status=502)

        return Response(result)
