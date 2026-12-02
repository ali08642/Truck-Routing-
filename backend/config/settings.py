"""Django settings. Anything deployment-specific comes from environment variables."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
if "pytest" not in sys.modules:
    load_dotenv(BASE_DIR / ".env")  # local development only; tests and hosts use explicit settings

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "api",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Stateless app: SQLite provides Django's migration/admin infrastructure.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

REDIS_URL = os.environ.get("REDIS_URL", "").strip()
FILE_CACHE_DIR = os.environ.get("FILE_CACHE_DIR", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
elif FILE_CACHE_DIR:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
            "LOCATION": FILE_CACHE_DIR,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "truck-routing",
        }
    }

USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if origin.strip().rstrip("/")
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "NUM_PROXIES": int(os.environ.get("API_NUM_PROXIES", "1")),
}

# "fake" = offline demo data; "tomtom" = production; "ors" = optional ORS.
ROUTING_PROVIDER = os.environ.get("ROUTING_PROVIDER", "fake").strip().lower()
TOMTOM_API_KEY = os.environ.get("TOMTOM_API_KEY", "")
TOMTOM_BASE_URL = os.environ.get("TOMTOM_BASE_URL", "https://api.tomtom.com")
GEOCODE_COUNTRY_SET = os.environ.get("GEOCODE_COUNTRY_SET", "US")
ORS_API_KEY = os.environ.get("ORS_API_KEY", "")
ORS_BASE_URL = os.environ.get("ORS_BASE_URL", "https://api.heigit.org")
OPEN_METEO_URL = os.environ.get("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
OPEN_METEO_PROXY_SECRET = os.environ.get("OPEN_METEO_PROXY_SECRET", "")
WEATHER_PROVIDER = os.environ.get("WEATHER_PROVIDER", "open_meteo").strip().lower()
WEATHERAPI_API_KEY = os.environ.get("WEATHERAPI_API_KEY", "")
WEATHERAPI_BASE_URL = os.environ.get("WEATHERAPI_BASE_URL", "https://api.weatherapi.com/v1")

MAX_DEPARTURE_LEAD_DAYS = int(os.environ.get("MAX_DEPARTURE_LEAD_DAYS", "10"))
DEFAULT_MAX_FORECAST_HOURS = 72 if WEATHER_PROVIDER == "weatherapi" else 15 * 24
MAX_FORECAST_HOURS = int(os.environ.get("MAX_FORECAST_HOURS", str(DEFAULT_MAX_FORECAST_HOURS)))
API_THROTTLING_ENABLED = os.environ.get("API_THROTTLING_ENABLED", "true").lower() not in {
    "0", "false", "no", "off"
}
API_THROTTLE_PER_MINUTE = os.environ.get("API_THROTTLE_PER_MINUTE", "10/min")
API_THROTTLE_PER_HOUR = os.environ.get("API_THROTTLE_PER_HOUR", "200/hour")

# Show the routing decisions (why an alternative was kept or rejected) in the terminal.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"api": {"level": "INFO"}},
}