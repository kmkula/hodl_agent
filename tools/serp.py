"""SerpAPI (Google Flights, Flights Calendar, Google Hotels) behind net.get_json.

No SERPAPI_KEY and no fixtures -> DEMO mode: deterministic synthetic results in the same JSON
shape as SerpAPI, flagged "_demo": true and labeled in the UI. The app stays clickable without
a key, and parsers run on the same structure either way.
"""
import contextvars
import hashlib
import math
import os
import random
from datetime import date, timedelta

import net

URL = "https://serpapi.com/search.json"


# Per-request override: the user picked "demo prices" for this plan (set by agent.run in its thread).
FORCE_DEMO: contextvars.ContextVar[bool] = contextvars.ContextVar("allin_force_demo", default=False)


def live_available() -> bool:
    return bool(os.environ.get("SERPAPI_KEY"))


def mode() -> str:
    """demo (no key: synthetic, deterministic) | replay (key + ALLIN_FIXTURES) | live.
    To replay recorded price fixtures offline, set SERPAPI_KEY to any value, e.g. 'replay'."""
    if FORCE_DEMO.get() or not os.environ.get("SERPAPI_KEY"):
        return "demo"
    return "replay" if os.environ.get("ALLIN_FIXTURES") else "live"


def search(engine: str, params: dict, center: tuple[float, float] | None = None, km: float = 0.0) -> dict:
    p = {"engine": engine, "hl": "en", "gl": "us", "currency": "USD", **params}
    m = mode()
    if m == "demo":
        return _synth(engine, p, center, km)
    if m == "live" or os.environ.get("ALLIN_RECORD"):
        p["api_key"] = os.environ["SERPAPI_KEY"]
    out = net.get_json(URL, p, ttl=6 * 3600, timeout=40)
    if isinstance(out, dict) and out.get("error"):
        # "Google hasn't returned any results" is a normal empty result, not a crash
        if "hasn't returned any results" in out["error"]:
            return {}
        raise RuntimeError(f"SerpAPI: {out['error'][:200]}")
    return out


# ---------------------------------------------------------------- synthetic demo data
AIRLINES = ["TAP Air Portugal", "United", "Delta", "JetBlue", "Air France", "KLM", "Lufthansa", "Iberia",
            "British Airways", "American", "Aer Lingus", "Icelandair"]


def _rng(*parts) -> random.Random:
    return random.Random(int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:12], 16))


def _pp_fare(km: float, outbound: str, ret: str, seed: str) -> float:
    d = date.fromisoformat(outbound)
    weekend = 1.12 if d.weekday() in (4, 5) else 1.0
    jitter = 0.85 + 0.3 * _rng(seed, outbound, ret).random()
    return (110 + 0.085 * km) * weekend * jitter


def _synth(engine: str, p: dict, center, km: float) -> dict:
    if engine == "google_flights":
        r = _rng(p["departure_id"], p["arrival_id"], p["outbound_date"], p["return_date"])
        adults = int(p.get("adults", 1))
        base = _pp_fare(km, p["outbound_date"], p["return_date"], p["departure_id"] + p["arrival_id"])
        hours = km / 800 + 0.6
        opts = []
        for i in range(6):
            stops = 0 if i < 2 else 1
            dur = int((hours + stops * (1.5 + r.random() * 2)) * 60)
            dep_h = r.choice([7, 9, 12, 16, 18, 19, 21, 22])
            dep = f"{p['outbound_date']} {dep_h:02d}:{r.choice(['00', '15', '30', '45'])}"
            arr_dt = (date.fromisoformat(p["outbound_date"]) + timedelta(days=1 if dep_h + dur / 60 + 5 >= 24 else 0))
            arr_h = int((dep_h + dur / 60 + 5) % 24)  # +5h: rough eastbound time-zone shift for the demo
            price = round(base * (1.0 + 0.12 * i - 0.25 * stops + r.uniform(-0.05, 0.05))) * adults
            airline = r.choice(AIRLINES)
            legs = [{"departure_airport": {"id": p["departure_id"], "name": p["departure_id"], "time": dep},
                     "arrival_airport": {"id": p["arrival_id"], "name": p["arrival_id"],
                                         "time": f"{arr_dt.isoformat()} {arr_h:02d}:10"},
                     "duration": dur, "airline": airline, "flight_number": f"{airline[:2].upper()} {r.randint(100, 999)}"}]
            opts.append({"flights": legs, "layovers": [{"duration": 95, "name": "Connection", "id": "XXX"}] * stops,
                         "total_duration": dur, "price": price, "type": "Round trip"})
        opts.sort(key=lambda o: o["price"])
        return {"_demo": True, "best_flights": opts[:2], "other_flights": opts[2:],
                "price_insights": {"lowest_price": opts[0]["price"], "price_level": "typical"}}
    if engine == "google_flights_calendar":
        start, end = date.fromisoformat(p["date_range_start"]), date.fromisoformat(p["date_range_end"])
        nights = int(p.get("round_trip_days", 7))
        adults = int(p.get("adults", 1))
        prices, d = [], start
        while d <= end:
            ret = (d + timedelta(days=nights)).isoformat()
            prices.append({"outbound_date": d.isoformat(), "return_date": ret,
                           "price": round(_pp_fare(km, d.isoformat(), ret, p["departure_id"] + p["arrival_id"])
                                          * 0.97) * adults})
            d += timedelta(days=1)
        lo = min(x["price"] for x in prices)
        for x in prices:
            x["low_price"] = x["price"] <= lo * 1.05
        return {"_demo": True, "prices": prices}
    if engine == "google_hotels":
        lat, lon = center or (0.0, 0.0)
        nights = (date.fromisoformat(p["check_out_date"]) - date.fromisoformat(p["check_in_date"])).days
        r = _rng(p["q"], p["check_in_date"], p["check_out_date"])
        level = float(p.get("_cost_level", 1.0))
        props = []
        for i in range(12):
            ang, dist_km = r.uniform(0, 2 * math.pi), r.uniform(0.3, 5.5)
            plat = lat + dist_km / 111 * math.cos(ang)
            plon = lon + dist_km / (111 * max(0.2, math.cos(math.radians(lat)))) * math.sin(ang)
            stars = r.choice([2, 3, 3, 4, 4, 5])
            nightly = round((45 + 38 * stars + r.uniform(-20, 40) - 6 * dist_km) * level)
            props.append({"type": "hotel", "name": f"Sample {['Guesthouse', 'Hotel', 'Suites', 'Inn'][i % 4]} {i + 1} (demo)",
                          "gps_coordinates": {"latitude": round(plat, 5), "longitude": round(plon, 5)},
                          "rate_per_night": {"lowest": f"${nightly}", "extracted_lowest": nightly},
                          "total_rate": {"lowest": f"${nightly * nights}", "extracted_lowest": nightly * nights},
                          "extracted_hotel_class": stars, "overall_rating": round(r.uniform(3.6, 4.8), 1),
                          "reviews": r.randint(40, 3000), "location_rating": round(r.uniform(2.5, 4.9), 1),
                          "amenities": r.sample(["Free Wi-Fi", "Breakfast", "Air conditioning", "Pool", "Kitchen"], 2)})
        return {"_demo": True, "properties": props}
    raise ValueError(engine)
