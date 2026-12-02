"""Record selected TomTom responses into the hermetic test-fixture directory.

Usage:
  TOMTOM_KEY=<key> python scripts/record_fixtures.py

Saved JSON is scrubbed of key/query credentials and should be reviewed before committing.
"""

import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import requests

BASE = "https://api.tomtom.com"
FIXTURE_DIR = Path(__file__).resolve().parents[1] / "backend" / "api" / "tests" / "fixtures"

CASES = {
    "atlanta_chicago": (33.749, -84.388, 41.8781, -87.6298),
    "dallas_houston": (32.7767, -96.7970, 29.7604, -95.3698),
    "la_nyc": (34.0522, -118.2437, 40.7128, -74.0060),
    "atlanta_marietta": (33.749, -84.388, 33.9526, -84.5499),
    "ocean_origin": (33.0, -72.0, 33.749, -84.388),
    "same_point": (33.749, -84.388, 33.749, -84.388),
}


def scrub_url(url: str) -> str:
    split = urlsplit(url)
    query = parse_qs(split.query, keep_blank_values=True)
    query.pop("key", None)
    return urlunsplit((split.scheme, split.netloc, split.path, urlencode(query, doseq=True), ""))


def main() -> int:
    key = os.environ.get("TOMTOM_KEY", "").strip()
    if not key:
        print("TOMTOM_KEY is required", file=sys.stderr)
        return 2

    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for name, (lat1, lon1, lat2, lon2) in CASES.items():
        url = f"{BASE}/routing/1/calculateRoute/{lat1},{lon1}:{lat2},{lon2}/json"
        params = {
            "key": key,
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "maxAlternatives": 3,
            "routeType": "fastest",
            "departAt": "2026-12-03T08:00:00Z",
        }
        response = requests.get(url, params=params, timeout=30)
        payload = response.json() if response.content else {"status": response.status_code}
        record = {
            "status": response.status_code,
            "url": scrub_url(response.url),
            "headers": {},
            "json": payload,
        }
        destination = FIXTURE_DIR / f"tomtom_{name}.json"
        destination.write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(f"recorded {name}: HTTP {response.status_code}")

    bad_url = f"{BASE}/search/2/geocode/Dallas.json"
    bad = requests.get(bad_url, params={"key": "BAD_KEY", "limit": 1, "countrySet": "US"}, timeout=30)
    bad_payload = bad.json() if bad.content else {"status": bad.status_code}
    (FIXTURE_DIR / "tomtom_bad_key.json").write_text(
        json.dumps({"status": bad.status_code, "url": scrub_url(bad.url), "headers": {}, "json": bad_payload}, indent=2),
        encoding="utf-8",
    )
    print(f"recorded bad_key: HTTP {bad.status_code}")
    return 0


if __name__ == "__main":
    raise SystemExit(main())
