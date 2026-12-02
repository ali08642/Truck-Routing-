from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .base import Providers


def get_providers() -> Providers:
    name = settings.ROUTING_PROVIDER
    if name == "fake":
        from .fake import FakeGeocoder, FakeRouter, FakeWeather

        return Providers(FakeGeocoder(), FakeRouter(), FakeWeather())
    if name == "ors":
        from .open_meteo import OpenMeteoWeather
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
            OpenMeteoWeather(settings.OPEN_METEO_URL),
        )
    if name in {"tomtom", "live"}:
        from .open_meteo import OpenMeteoWeather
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
            OpenMeteoWeather(settings.OPEN_METEO_URL),
        )
    raise ImproperlyConfigured(
        f"Unknown ROUTING_PROVIDER '{name}' (use 'fake', 'tomtom', or 'ors')."
    )
