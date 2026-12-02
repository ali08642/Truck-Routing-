"""The pipeline: geocode -> routes -> checkpoints -> ETAs -> weather -> risk -> recommend."""

from datetime import datetime, timedelta, timezone

from django.conf import settings

from routing_core.geo import simplify
from routing_core.ranking import Checkpoint, Route, recommend
from routing_core.risk import Risk, assess_weather
from routing_core.sampling import haversine_miles, resolve_spacing, sample_checkpoints

from .providers.base import InvalidTripRequest, ProviderError, Providers, RawRoute
from .time_utils import InvalidDepartureTime, resolve_departure, timezone_name


# Drawing needs far fewer points than sampling does; ~160 m keeps the shape but shrinks the payload.
DISPLAY_TOLERANCE_MILES = 0.1


def _ceil_to_hour(when: datetime) -> datetime:
    floor = when.replace(minute=0, second=0, microsecond=0)
    return floor if when == floor else floor + timedelta(hours=1)


def _iso_utc(when: datetime) -> str:
    return when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _elapsed_hours(route: RawRoute, mile: float, sampled_length: float) -> float:
    if route.progress and len(route.progress) >= 2 and sampled_length > 0:
        target = (mile / sampled_length) * route.distance_miles
        progress = sorted(route.progress, key=lambda point: point.distance_miles)
        progress = [
            point for point in progress
            if 0 <= point.distance_miles <= route.distance_miles
            and 0 <= point.time_hours <= route.duration_hours
        ]
        if progress and progress[0].distance_miles != 0:
            progress = [RouteProgress(0, 0), *progress]
        if progress and progress[-1].distance_miles != route.distance_miles:
            progress = [*progress, RouteProgress(route.distance_miles, route.duration_hours)]
        if progress and progress[0].distance_miles <= target <= progress[-1].distance_miles:
            for left, right in zip(progress, progress[1:]):
                if target <= right.distance_miles:
                    distance = right.distance_miles - left.distance_miles
                    if distance <= 0:
                        return right.time_hours
                    fraction = (target - left.distance_miles) / distance
                    return left.time_hours + fraction * (right.time_hours - left.time_hours)
    return route.duration_hours * (mile / sampled_length if sampled_length > 0 else 0.0)


def analyze_trip(
    *,
    origin: str,
    destination: str,
    departure: datetime,
    load_lb: float,
    spacing_requested: str | int = "auto",
    providers: Providers,
) -> dict:
    start = providers.geocoder.geocode(origin)
    end = providers.geocoder.geocode(destination)
    if haversine_miles(start.coordinates, end.coordinates) < 0.1:
        raise InvalidTripRequest("Origin and destination must be at least 0.1 miles apart.")
    origin_tz = timezone_name(start.lat, start.lon) or "UTC"
    try:
        departure_utc = resolve_departure(
            departure,
            origin_tz,
            max_lead_days=settings.MAX_DEPARTURE_LEAD_DAYS,
        )
    except InvalidDepartureTime as exc:
        raise InvalidTripRequest(str(exc)) from exc

    raw_routes = providers.router.get_routes(start.coordinates, end.coordinates, departure_utc)
    if not raw_routes:
        raise ProviderError("No routes found between those locations.")

    spacing_used, spacing_coarsened = resolve_spacing(
        spacing_requested,
        [route.distance_miles for route in raw_routes],
    )
    spacing_warning = (
        f"Checkpoint spacing was coarsened to {spacing_used} miles to stay within the 150-checkpoint limit."
        if spacing_coarsened
        else None
    )
    forecast_end = datetime.now(timezone.utc) + timedelta(hours=settings.MAX_FORECAST_HOURS)

    # 1) Place checkpoints and work out when the truck reaches each one.
    plans = []
    weather_requests = []
    for raw in raw_routes:
        try:
            samples = sample_checkpoints(raw.geometry, spacing_used)
        except ValueError as exc:
            raise InvalidTripRequest(str(exc)) from exc
        route_len = samples[-1].mile
        etas = [departure_utc + timedelta(hours=_elapsed_hours(raw, s.mile, route_len)) for s in samples]
        for sample, eta in zip(samples, etas):
            if max(eta, _ceil_to_hour(eta)) > forecast_end:
                raise InvalidTripRequest(
                    "A route checkpoint falls beyond the available weather forecast. Choose an earlier departure or shorter trip."
                )
        plans.append((raw, samples, etas))
        weather_requests += [(s.lat, s.lon, e) for s, e in zip(samples, etas)]

    # 2) One batched weather call for every checkpoint of every route.
    weather = providers.weather.get_weather(weather_requests)
    if len(weather) != len(weather_requests):
        raise ProviderError("Weather service returned an incomplete response.")

    # 3) Classify risk at each checkpoint.
    cursor = 0
    routes: list[Route] = []
    checkpoint_json: dict[str, list[dict]] = {}
    for raw, samples, etas in plans:
        core_cps, json_cps = [], []
        for s, eta in zip(samples, etas):
            w = weather[cursor]
            cursor += 1
            a = assess_weather(w.wind_mph, w.rain_in_hr, w.snow_in_hr, load_lb)
            point_tz = timezone_name(s.lat, s.lon, origin_tz) or origin_tz
            core_cps.append(Checkpoint(s.lat, s.lon, s.segment_miles, a.level, _iso_utc(eta)))
            json_cps.append(
                {
                    "lat": round(s.lat, 5),
                    "lon": round(s.lon, 5),
                    "mile": round(s.mile, 1),
                    "start_mile": round(s.start_mile, 1),
                    "end_mile": round(s.end_mile, 1),
                    "segment_miles": round(s.segment_miles, 1),
                    "eta": _iso_utc(eta),
                    "tz": point_tz,
                    "wind_mph": w.wind_mph,
                    "rain_in_hr": w.rain_in_hr,
                    "snow_in_hr": w.snow_in_hr,
                    "risk": a.level.name.lower(),
                    "driver": a.driver,
                    "load_rule_applied": a.load_rule_applied,
                }
            )
        routes.append(Route(raw.route_id, raw.distance_miles, raw.duration_hours, core_cps))
        checkpoint_json[raw.route_id] = json_cps

    # 4) Rank routes.
    rec = recommend(routes)
    rank_of = {s.route_id: i + 1 for i, s in enumerate(rec.ranked)}
    summary_of = {s.route_id: s for s in rec.ranked}

    out_routes = []
    for raw, _samples, _etas in plans:
        s = summary_of[raw.route_id]
        out_routes.append(
            {
                "id": raw.route_id,
                "rank": rank_of[raw.route_id],
                "is_recommended": raw.route_id == rec.best.route_id,
                "distance_miles": round(raw.distance_miles, 1),
                "duration_hours": round(raw.duration_hours, 2),
                "spacing_miles": spacing_used,
                "geometry": [[round(la, 5), round(lo, 5)] for la, lo in simplify(raw.geometry, DISPLAY_TOLERANCE_MILES)],
                "summary": {
                    "miles_by_risk": {r.name.lower(): round(s.miles_by_risk[r], 1) for r in Risk},
                    "avg_risk": round(s.avg_risk, 2),
                    "worst_risk": s.worst_risk.name.lower(),
                },
                "checkpoints": checkpoint_json[raw.route_id],
            }
        )

    return {
        "origin": {
            "query": origin,
            "resolved_address": start.resolved_address,
            "lat": start.lat,
            "lon": start.lon,
        },
        "destination": {
            "query": destination,
            "resolved_address": end.resolved_address,
            "lat": end.lat,
            "lon": end.lon,
        },
        "origin_tz": origin_tz,
        "departure_time": _iso_utc(departure_utc),
        "load_lb": load_lb,
        "spacing_requested": spacing_requested,
        "spacing_used": spacing_used,
        "recommended_route_id": rec.best.route_id,
        "fastest_route_id": rec.fastest.route_id,
        "vs_fastest": {
            "extra_hours": round(rec.best.duration_hours - rec.fastest.duration_hours, 2),
            "severe_miles_avoided": round(rec.fastest.severe_miles - rec.best.severe_miles, 1),
            "high_miles_avoided": round(rec.fastest.high_miles - rec.best.high_miles, 1),
            "no_travel_miles_avoided": round(rec.fastest.no_travel_miles - rec.best.no_travel_miles, 1),
        },
        "decided_by": rec.decided_by,
        "explanation": _explain_fastest_tradeoff(rec.explanation, rec.best, rec.fastest),
        "warnings": _warnings(out_routes, rec.best, spacing_warning),
        "routes": out_routes,
    }


def _explain_fastest_tradeoff(explanation: str, best, fastest) -> str:
    if best.route_id == fastest.route_id:
        return explanation
    extra_hours = best.duration_hours - fastest.duration_hours
    avoided = []
    for key, label in (
        ("no_travel_miles", "No-Travel"),
        ("severe_miles", "Severe"),
        ("high_miles", "High"),
    ):
        amount = getattr(fastest, key) - getattr(best, key)
        if amount > 0:
            avoided.append(f"{amount:.0f} mi of {label}")
    if extra_hours > 0 and avoided:
        tradeoff = f"{extra_hours:.1f} h slower than the fastest and avoids " + " and ".join(avoided)
    elif extra_hours > 0:
        tradeoff = f"{extra_hours:.1f} h slower than the fastest"
    else:
        tradeoff = "the same travel time as the fastest route"
    return f"{explanation} The recommendation is {tradeoff}."


def _warnings(routes, best, spacing_warning: str | None) -> list[str]:
    warnings = []
    if len(routes) < 3:
        warnings.append(f"Only {len(routes)} distinct route(s) could be found for this trip.")
    if best.no_travel_miles > 0:
        warnings.append("Every route crosses No-Travel conditions; consider changing the departure time.")
    if best.severe_miles > 0:
        warnings.append("The recommended route includes Severe weather exposure.")
    if spacing_warning:
        warnings.append(spacing_warning)
    return warnings
