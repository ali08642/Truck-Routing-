"""Small deployed-backend smoke check. Never prints API keys or secrets."""

import sys
import time
from datetime import datetime, timedelta, timezone

import requests


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/smoke_live.py https://your-api.example", file=sys.stderr)
        return 2

    base = sys.argv[1].rstrip("/")
    started = time.monotonic()
    try:
        health = requests.get(f"{base}/api/health/", timeout=30)
        health_elapsed = time.monotonic() - started

        departure = (datetime.now(timezone.utc) + timedelta(hours=3)).replace(
            second=0, microsecond=0
        ).isoformat()
        analysis_started = time.monotonic()
        analysis = requests.post(
            f"{base}/api/routes/analyze/",
            json={
                "origin": "Atlanta, GA",
                "destination": "Chicago, IL",
                "departure_time": departure,
                "load_lb": 40000,
                "spacing_miles": "auto",
            },
            timeout=90,
        )
        analysis_elapsed = time.monotonic() - analysis_started

        print(f"health status={health.status_code} elapsed={health_elapsed:.2f}s")
        print(f"analysis status={analysis.status_code} elapsed={analysis_elapsed:.2f}s")
        if health.status_code == 200:
            print("health=ok")
        if analysis.status_code == 200:
            data = analysis.json()
            print(f"routes={len(data.get('routes', []))}")
            print(f"recommended={data.get('recommended_route_id', 'unknown')}")
        else:
            detail = analysis.json().get("detail") if analysis.headers.get("content-type", "").startswith("application/json") else "request failed"
            print(f"detail={detail}")
        return 0 if health.status_code == 200 and analysis.status_code == 200 else 1
    except requests.RequestException as exc:
        print(f"smoke failed: {type(exc).__name__}")
        return 1


if __name__ == "__main":
    raise SystemExit(main())
