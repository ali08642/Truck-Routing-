from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .base import Providers


def _get_weather_provider():
    if settings.WEATHER_PROVIDER == "open_meteo":
        from .open_meteo import OpenMeteoWeather

        return OpenMeteoWeather(
            settings.OPEN_METEO_URL,
            proxy_secret=settings.OPEN_METEO_PROXY_SECRET,
        )
    if settings.WEATHER_PROVIDER == "weatherapi":
        from .weatherapi import WeatherApiWeather

        if not settings.WEATHERAPI_API_KEY:
            raise ImproperlyConfigured(
                "WEATHER_PROVIDER=weatherapi needs WEATHERAPI_API_KEY to be set."
            )
        return WeatherApiWeather(
            settings.WEATHERAPI_API_KEY,
            base_url=settings.WEATHERAPI_BASE_URL,
        )
    raise ImproperlyConfigured(
        f"Unknown WEATHER_PROVIDER '{settings.WEATHER_PROVIDER}' "
        "(use 'open_meteo' or 'weatherapi')."
    )


def get_providers() -> Providers:
    name = settings.ROUTING_PROVIDER
    if name == "fake":
        from .fake import FakeGeocoder, FakeRouter, FakeWeather

        return Providers(FakeGeocoder(), FakeRouter(), FakeWeather())
    if name == "ors":
        from .ors import OrsGeocoder, OrsRouter
        from .cached import CachedGeocoder

        if not settings.ORS_API_KEY:
            raise ImproperlyConfigured("ROUTING_PROVIDER=ors needs ORS_API_KEY to be set.")
        return Providers(
            CachedGeocoder(
                OrsGeocoder(settings.ORS_API_KEY, settings.ORS_BASE_URL),
                namespace="ors-us",
            ),
            OrsRouter(settings.ORS_API_KEY, settings.ORS_BASE_URL),
            _get_weather_provider(),
        )
    if name in {"tomtom", "live"}:
        from .tomtom import TomTomProvider
        from .cached import CachedGeocoder

        if not settings.TOMTOM_API_KEY:
            raise ImproperlyConfigured("ROUTING_PROVIDER=tomtom needs TOMTOM_API_KEY to be set.")
        tomtom = TomTomProvider(
            settings.TOMTOM_API_KEY,
            base_url=settings.TOMTOM_BASE_URL,
            country_set=settings.GEOCODE_COUNTRY_SET,
        )
        return Providers(
            CachedGeocoder(tomtom, namespace=f"tomtom-{settings.GEOCODE_COUNTRY_SET}"),
            tomtom,
            _get_weather_provider(),
        )
    raise ImproperlyConfigured(
        f"Unknown ROUTING_PROVIDER '{name}' (use 'fake', 'tomtom', or 'ors')."
    )
