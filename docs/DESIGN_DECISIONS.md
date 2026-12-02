# Design decisions (my talking points)

## 1. Architecture: a pure core with thin layers around it
- `routing_core/` has the logic that decides correctness (risk, ranking, sampling, geometry). It imports
  no Django and does no network calls, so it is fast to test (no mocks) and easy to reason about.
- `api/` is the Django layer: validate input, call the pipeline, return JSON.
- `providers/` hides the outside world (geocoding, routing, weather) behind small interfaces. The pipeline
  doesn't know whether it is talking to ORS or to fakes. I can swap vendors, run offline, and test the
  pipeline without keys. (Adapter / dependency-inversion pattern.)

## 2. Weather is sampled at the truck's estimated ETA
- Naive departure values are local to the origin and resolved with `timezonefinder` plus `zoneinfo`; nonexistent DST times are rejected and ambiguous times use the first occurrence (`fold=0`). Offset-aware values are trusted.
- TomTom progress points provide cumulative distance/time. Checkpoint ETA time is interpolated against those points; if progress is unavailable, the pipeline falls back to duration proportional to route mileage.
- Wind uses the nearest hourly forecast stamp. Rain and snowfall use the stamp at the end of the hour containing the ETA; an ETA exactly on the hour uses that hour.
- Timestamps are returned in UTC with `Z`; the response carries the origin IANA zone and each checkpoint's IANA zone. The browser formats the local time and zone abbreviation.

## 3. Checkpoint spacing and ownership
- The user selects Auto, 10, 25, or 50 miles; one spacing applies to every route. Auto chooses using the shortest route distance.
- The service caps each route at 150 checkpoints. It coarsens to the smallest larger available interval that fits and returns a warning; if 50 miles cannot fit, it rejects the request.
- Samples include the origin, interval points, and destination. Each sample owns the interval bounded by the midpoints to its neighboring samples. `start_mile`/`end_mile` tile the complete route and drive both risk-mile summaries and map coloring.

## 4. Risk rules
- Overall risk = worst of wind, rain, snow, and the load-rule override.
- Ambiguous boundaries are decided once, in one place, and tested (see `risk.py` docstring).
- Load rules use strict ">" as written.

## 5. Recommendation order
No Travel miles > Severe miles > High miles > mile-weighted average risk > duration. No Travel is a deliberate extension of the brief: if all choices are dangerous, prefer the least exposure and warn the user. Comparison is strict lexicographic with no rounding tolerance; exact ties retain provider order. The response includes the fastest route, the recommended-vs-fastest tradeoff, and warnings for limited options or severe/No-Travel exposure.

## 6. Providers and route alternatives
- `ROUTING_PROVIDER=fake` is the hermetic/offline default. `tomtom` is production and `ors` is an optional adapter using the HeiGIT host and current paths.
- TomTom requests fastest commercial-truck routing with up to three native alternatives (four total including the best route). Candidates are deduplicated at 85% overlap within 2 miles and candidates over 40% slower or longer than the fastest are dropped; at most three remain.
- If fewer than three remain, the provider tries the existing midpoint waypoint heuristic with at most two additional calls. Fewer than three is a warning, not a request failure.
- Provider progress is used for ETAs where available. Geocoding returns and displays the resolved address because ambiguous names can silently map to another place.

## 7. Performance and resilience
- Weather locations are deduplicated to 2 decimals and hourly values are cached for 30 minutes; successful geocoding is cached for 24 hours. Open-Meteo batches up to 100 locations per call. WeatherAPI.com makes one call per unique location (bulk is paid); the free-plan three-day forecast is used with a 72-hour default horizon. Cache outages fail open.
- Route geometries are simplified before response serialization; checkpoint sampling uses provider geometry and progress.
- Heatmap cells are filtered to a 35-mile buffer around the union of returned routes, capped at 120 cells. The API returns one compact risk-only payload with 49 frames (hours 0–48); the browser scrubs locally on a single canvas.
- Transient network and 5xx failures retry up to three times with exponential backoff and jitter. HTTP 429 fails immediately without waiting for `Retry-After`; API endpoints return a generic 503. Timeouts are bounded. API keys in query parameters are redacted from diagnostics.

## 8. Error design and limits
- 400: user-fixable input, geocoding, same/near-identical endpoints, DST gaps, departure/forecast bounds, invalid geometry, or no drivable road.
- 429: this API's configurable throttle. 503: an upstream rate limit. 502: a generic upstream failure; details are logged server-side only.
- Missing, non-finite, or structurally incomplete weather data is an error, never calm weather. Throttling can be disabled for reviewers behind a shared proxy IP; configure `API_NUM_PROXIES` to match the trusted proxy chain.

## 9. Stateless backend and cache
No application database. Use Redis when configured with `REDIS_URL`, file cache with `FILE_CACHE_DIR`, or local memory otherwise. Local memory is correct for one worker but does not share cache across workers. `docker-compose.yml` provides an ephemeral Redis instance for development.

## Known limitations / what I'd do next
- Sustained wind is used, not gusts (gusts matter a lot for high-profile trailers).
- TomTom vehicle routing uses the commercial truck class, but does not send `load_lb` as vehicle weight: the input is cargo only and gross vehicle weight is unknown. Dimensions, axle limits, and permits are also not collected.
- Route alternatives remain bounded by the routing provider's data and the fallback waypoint heuristic; they are not guaranteed to be three nationally optimal corridors.
- ETA does not model driver breaks or future congestion beyond provider progress/route estimates.
- File and local-memory caches are not shared across multiple processes; use Redis for multi-worker deployments.
