"""Every outbound HTTP call goes through get_json: cache-first, with record/replay for evals.

Modes (env):
  default            live call, cached in SQLite for `ttl` seconds
  ALLIN_FIXTURES=dir replay from dir/<key>.json; a missing fixture raises (evals stay reproducible)
  + ALLIN_RECORD=1   live call on a miss and write the fixture (record once, replay forever)

Privacy: requests carry a generic User-Agent and only trip parameters (cities, dates, party size),
never names or emails.
"""
import hashlib
import json
import os
import re
import time
from urllib.parse import urlsplit

import requests

import db

UA = "AllIn-trip-planner/0.1 (student project; generic client)"
SECRET_PARAMS = {"api_key"}


SECRET_ENV = ("SERPAPI_KEY", "PARLEY_API_KEY", "OPENAI_API_KEY", "ACCESS_CODE")
_SECRET_RE = re.compile(r"((?:api_key|apikey|key|token|access_code)=)[^&\s'\"]+", re.I)


class FixtureMissing(RuntimeError):
    pass


class UpstreamError(RuntimeError):
    """A failed outbound call, described by host and status only: never the URL or its query string."""


def redact(text) -> str:
    """Remove secrets from any text that may reach a user, a log or the model."""
    s = _SECRET_RE.sub(r"\1[redacted]", str(text))
    for name in SECRET_ENV:
        v = os.environ.get(name, "")
        if len(v) >= 8:
            s = s.replace(v, "[redacted]")
    return s


def key_for(url: str, params: dict) -> str:
    clean = {k: params[k] for k in sorted(params) if k not in SECRET_PARAMS}
    return hashlib.sha1((url + "?" + json.dumps(clean, sort_keys=True, default=str)).encode()).hexdigest()[:20]


def _fixture_path(key: str) -> str | None:
    d = os.environ.get("ALLIN_FIXTURES")
    return os.path.join(d, key + ".json") if d else None


def get_json(url: str, params: dict | None = None, ttl: float = 6 * 3600, timeout: float = 20):
    params = params or {}
    key = key_for(url, params)
    fx = _fixture_path(key)
    if fx:
        if os.path.exists(fx):
            with open(fx, encoding="utf-8") as f:
                return json.load(f)
        if not os.environ.get("ALLIN_RECORD"):
            raise FixtureMissing(f"no fixture for {url.split('?')[0]} {key}")
    else:
        hit = db.cache_get(key, ttl)
        if hit is not None:
            return hit
    host = urlsplit(url).netloc or "upstream"
    # requests puts the full URL (query string, so api_key too) into HTTPError, Timeout and ConnectionError
    # messages. Replace every such error with one naming only the host, and drop the original (`from None`)
    # so a traceback in the logs doesn't carry it either.
    try:
        for attempt in range(3):
            r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=timeout)
            if r.status_code not in (429, 502, 503) or attempt == 2:
                break
            ra = r.headers.get("Retry-After", "")
            time.sleep(min(5.0, float(ra)) if ra.isdigit() else 1.5 * (attempt + 1))
    except requests.Timeout:
        raise UpstreamError(f"{host} timed out") from None
    except requests.RequestException as e:
        raise UpstreamError(f"{host} unreachable ({type(e).__name__})") from None
    if r.status_code >= 400:
        raise UpstreamError(f"{host} returned HTTP {r.status_code}")
    try:
        body = r.json()
    except ValueError:
        raise UpstreamError(f"{host} returned a non-JSON response") from None
    if fx:
        with open(fx, "w", encoding="utf-8") as f:
            json.dump(body, f)
    else:
        db.cache_put(key, body)
    return body
