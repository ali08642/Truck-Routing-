import os

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from api.services.providers import get_providers
from api.services.providers.cached import CachedGeocoder
from api.services.providers.fake import FakeGeocoder, FakeRouter, FakeWeather
from api.services.providers.tomtom import TomTomProvider
from api.services.providers.open_meteo import OpenMeteoWeather
from api.services.providers.weatherapi import WeatherApiWeather


def test_fake_provider_is_selected_when_live_environment_is_set(monkeypatch):
    monkeypatch.setenv("ROUTING_PROVIDER", "tomtom")
    monkeypatch.setenv("TOMTOM_API_KEY", "machine-live-key")
    assert os.environ["ROUTING_PROVIDER"] == "tomtom"

    with override_settings(ROUTING_PROVIDER="fake", TOMTOM_API_KEY=""):
        providers = get_providers()
    assert isinstance(providers.geocoder, FakeGeocoder)


def test_fake_provider_is_selected_without_credentials():
    with override_settings(ROUTING_PROVIDER="fake"):
        providers = get_providers()
    assert isinstance(providers.geocoder, FakeGeocoder)
    assert isinstance(providers.router, FakeRouter)
    assert isinstance(providers.weather, FakeWeather)


def test_tomtom_keeps_open_meteo_as_the_default_weather_provider():
    with override_settings(
        ROUTING_PROVIDER="tomtom",
        TOMTOM_API_KEY="test-key",
        TOMTOM_BASE_URL="https://tomtom.test",
        GEOCODE_COUNTRY_SET="US",
        WEATHER_PROVIDER="open_meteo",
        OPEN_METEO_URL="https://meteo.test",
    ):
        providers = get_providers()
    assert isinstance(providers.geocoder, CachedGeocoder)
    assert isinstance(providers.geocoder.provider, TomTomProvider)
    assert isinstance(providers.router, TomTomProvider)
    assert isinstance(providers.weather, OpenMeteoWeather)


def test_weatherapi_can_be_selected_for_live_routing():
    with override_settings(
        ROUTING_PROVIDER="tomtom",
        TOMTOM_API_KEY="test-key",
        TOMTOM_BASE_URL="https://tomtom.test",
        GEOCODE_COUNTRY_SET="US",
        WEATHER_PROVIDER="weatherapi",
        WEATHERAPI_API_KEY="weather-test-key",
        WEATHERAPI_BASE_URL="https://weatherapi.test/v1",
    ):
        providers = get_providers()

    assert isinstance(providers.weather, WeatherApiWeather)
    assert providers.weather.api_key == "weather-test-key"
    assert providers.weather.base_url == "https://weatherapi.test/v1"


def test_weatherapi_requires_its_key_when_selected():
    with override_settings(
        ROUTING_PROVIDER="tomtom",
        TOMTOM_API_KEY="test-key",
        WEATHER_PROVIDER="weatherapi",
        WEATHERAPI_API_KEY="",
    ):
        with pytest.raises(ImproperlyConfigured, match="WEATHERAPI_API_KEY"):
            get_providers()


def test_legacy_live_value_maps_to_tomtom():
    with override_settings(
        ROUTING_PROVIDER="live",
        TOMTOM_API_KEY="test-key",
        TOMTOM_BASE_URL="https://tomtom.test",
        GEOCODE_COUNTRY_SET="US",
        WEATHER_PROVIDER="open_meteo",
        OPEN_METEO_URL="https://meteo.test",
    ):
        providers = get_providers()
    assert isinstance(providers.geocoder.provider, TomTomProvider)
    assert isinstance(providers.router, TomTomProvider)


def test_tomtom_provider_requires_its_key():
    with override_settings(ROUTING_PROVIDER="tomtom", TOMTOM_API_KEY=""):
        with pytest.raises(ImproperlyConfigured, match="TOMTOM_API_KEY"):
            get_providers()


def test_ors_remains_optional_and_requires_its_key():
    with override_settings(ROUTING_PROVIDER="ors", ORS_API_KEY=""):
        with pytest.raises(ImproperlyConfigured, match="ORS_API_KEY"):
            get_providers()
