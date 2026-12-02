# Weather-Aware Truck Routing

A weather-aware trucking route comparison app with a Django/DRF API and React/TypeScript/Vite frontend.

## Architecture

- `frontend/`: React 19, TypeScript, Vite, Tailwind, Leaflet, Vitest.
- `backend/`: Django REST Framework API.
- `backend/routing_core/`: framework-independent geometry, sampling, risk, ranking, and heatmap logic.
- `backend/api/services/providers/`: fake, TomTom, ORS, Open-Meteo, WeatherAPI.com, cache, and HTTP adapters.

## Environment variables

Names only; do not commit values:

- `ROUTING_PROVIDER=fake|tomtom|ors`
- `TOMTOM_API_KEY`
- `TOMTOM_BASE_URL`
- `GEOCODE_COUNTRY_SET`
- `ORS_API_KEY`
- `ORS_BASE_URL`
- `OPEN_METEO_URL`
- `WEATHER_PROVIDER=open_meteo|weatherapi`
- `WEATHERAPI_API_KEY`
- `WEATHERAPI_BASE_URL`
- `DJANGO_SECRET_KEY`
- `DJANGO_DEBUG`
- `DJANGO_ALLOWED_HOSTS`
- `CORS_ALLOWED_ORIGINS`
- `REDIS_URL`
- `FILE_CACHE_DIR`
- `MAX_DEPARTURE_LEAD_DAYS`
- `MAX_FORECAST_HOURS`
- `API_THROTTLING_ENABLED`
- `API_THROTTLE_PER_MINUTE`
- `API_THROTTLE_PER_HOUR`
- `API_NUM_PROXIES`
- `VITE_API_BASE_URL`

Backend and frontend examples are in `backend/.env.example` and `frontend/.env.example`.

## Local setup

Backend:

```powershell
cd backend
python -m pip install -r requirements.txt -r requirements-dev.txt
python manage.py runserver 127.0.0.1:8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

## Tests

```powershell
cd backend
python -m pytest

cd ../frontend
npm run lint
npm test
npm run build
```

## Provider and routing notes

- TomTom is the production routing/geocoding provider and uses truck-commercial routing.
- Live routing uses Open-Meteo by default; `WEATHER_PROVIDER=weatherapi` selects WeatherAPI.com and requires `WEATHERAPI_API_KEY`. Its free plan provides three days of hourly forecast, so the default `MAX_FORECAST_HOURS` becomes 72 when selected. The adapter retains the 30-minute location/hour cache and fetches each distinct location separately (bulk lookup is not on the free plan).
- Upstream HTTP 429 responses fail immediately and surface as HTTP 503; the app never sleeps for the provider's `Retry-After` period.
- `load_lb` is cargo weight only. It affects weather/load risk rules but is not sent as TomTom gross vehicle weight.
- ORS is optional and has its own host/limit constraints.
- Sustained wind is used, not gusts.
- Departure may be naive origin-local time or an offset-aware ISO timestamp.
- The app uses DST-aware IANA zones, UTC API timestamps, nearest-hour wind, and end-of-hour rain/snow semantics.

## Live smoke check

```powershell
python scripts/smoke_live.py https://your-api.example
```

The script prints status codes and timing only. It never prints API keys or secret values.

## Loom outline

1. Demo origin, destination, cargo weight, departure, and spacing.
2. Explain route alternatives and the recommendation tradeoff.
3. Show route/checkpoint risk colors, map popup, and 0–48 hour heatmap.
4. Explain backend/provider separation and weather ETA semantics.
5. Show tests, deployment configuration, and remaining limitations.

## Render

`render.yaml` is retained as unused legacy configuration. Use PythonAnywhere or another Django host explicitly and never commit secret values.
