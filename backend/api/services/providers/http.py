"""Shared HTTP behavior: bounded retries, redacted diagnostics, and JSON parsing."""

import logging
import random
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests

from .base import ProviderError

logger = logging.getLogger(__name__)
RETRY_BACKOFF_SECONDS = 0.6  # tests set this to 0
SECRET_QUERY_RE = re.compile(r"(?i)([?&](?:api[_-]?key|key|subscription-key|token)=)[^&\s]+")


def redact_sensitive(value: str) -> str:
    return SECRET_QUERY_RE.sub(r"\1[REDACTED]", value)


def _endpoint(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.netloc}{parsed.path}"


def _retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


class UpstreamHTTPError(ProviderError):
    """The service answered with a 4xx (our request was refused or invalid)."""

    def __init__(self, status: int, detail: str):
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status
        self.detail = detail


def _detail(resp: requests.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return redact_sensitive(resp.text[:200])
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):  # OpenRouteService: {"error": {"message": ...}}
            return redact_sensitive(str(err.get("message") or err))
        if err is True:  # Open-Meteo: {"error": true, "reason": ...}
            return redact_sensitive(str(body.get("reason", "unknown error")))
        if err:
            return redact_sensitive(str(err))
    return redact_sensitive(str(body)[:200])


def request_json(
    session: requests.Session,
    method: str,
    url: str,
    *,
    timeout: float = 30,
    retries: int = 2,
    **kwargs,
):
    """Call an API and return parsed JSON.

    Retries network errors, 429 and 5xx (with growing delay). Other 4xx raise
    UpstreamHTTPError immediately because repeating a bad request won't help.
    """
    last_error: ProviderError | None = None
    retry_after = None
    for attempt in range(retries + 1):
        if attempt:
            base_delay = RETRY_BACKOFF_SECONDS * (2 ** (attempt - 1))
            time.sleep(max(retry_after or 0.0, base_delay + random.uniform(0, base_delay)))
            retry_after = None
        try:
            resp = session.request(method, url, timeout=timeout, **kwargs)
        except requests.RequestException as exc:
            detail = redact_sensitive(str(exc))
            last_error = ProviderError("Could not reach the service.", detail=detail)
            continue
        if resp.status_code == 429:
            retry_after = _retry_after_seconds(resp.headers.get("Retry-After"))
            last_error = ProviderError(
                "The service's rate limit was reached.", detail=redact_sensitive(_detail(resp))
            )
            continue
        if resp.status_code >= 500:
            last_error = ProviderError(
                f"The service had an internal error (HTTP {resp.status_code}).",
                detail=redact_sensitive(_detail(resp)),
            )
            continue
        if resp.status_code >= 400:
            raise UpstreamHTTPError(resp.status_code, _detail(resp))
        try:
            return resp.json()
        except ValueError:
            raise ProviderError("The service returned a response we could not read.") from None
    if last_error is None:
        raise ProviderError("The service could not be reached.")
    logger.warning(
        "Upstream request failed method=%s endpoint=%s error=%s detail=%s",
        method,
        _endpoint(url),
        type(last_error).__name__,
        redact_sensitive(last_error.detail or str(last_error)),
    )
    raise last_error
