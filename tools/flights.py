"""Flights via SerpAPI: price calendar (one call covers a +/- flex window) and itinerary search."""
import os
from datetime import date, timedelta

from tools import geo, links, serp

# How SerpAPI reports `price` when adults > 1. Verify once with scripts/check_serp.py.
PRICE_BASIS = os.environ.get("ALLIN_FLIGHT_PRICE", "total")   # "total" | "per_person"
FLEX_DAYS = 2


def _total(price: float, travelers: int) -> float:
    return price * travelers if PRICE_BASIS == "per_person" else price


def trip_km(trip: dict) -> float:
    o, d = trip["origin"], trip["destination"]
    return geo.km((o["lat"], o["lon"]), (d["lat"], d["lon"]))


def allowed_window(trip: dict, outbound: str, ret: str) -> str | None:
    """None if the date pair is inside the user's flex window, else the reason it isn't."""
    try:
        o, r = date.fromisoformat(outbound), date.fromisoformat(ret)
    except ValueError:
        return "dates must be YYYY-MM-DD"
    flex = FLEX_DAYS if trip["flex"] else 0
    d0, r0 = date.fromisoformat(trip["depart"]), date.fromisoformat(trip["return"])
    if abs((o - d0).days) > flex or abs((r - r0).days) > flex:
        return f"dates must be within {flex} day(s) of the requested {trip['depart']} to {trip['return']}"
    if r <= o:
        return "return must be after outbound"
    if o <= date.today():
        return "outbound must be in the future"
    return None


def calendar(trip: dict) -> list[dict]:
    """Prices for every outbound date in depart±2 with the same trip length, one API call."""
    d0 = date.fromisoformat(trip["depart"])
    start = max(d0 - timedelta(days=FLEX_DAYS), date.today() + timedelta(days=1))
    raw = serp.search("google_flights_calendar", {
        "departure_id": trip["origin"]["iata"], "arrival_id": trip["destination"]["iata"], "type": 1,
        "date_range_start": start.isoformat(), "date_range_end": (d0 + timedelta(days=FLEX_DAYS)).isoformat(),
        "round_trip_days": trip["nights"], "adults": trip["travelers"]}, km=trip_km(trip))
    out = []
    for p in raw.get("prices", []):
        if p.get("price") is None or not p.get("return_date"):
            continue
        if allowed_window(trip, p["outbound_date"], p["return_date"]):
            continue
        out.append({"outbound": p["outbound_date"], "return": p["return_date"],
                    "total_usd": _total(float(p["price"]), trip["travelers"]),
                    "requested": p["outbound_date"] == trip["depart"] and p["return_date"] == trip["return"]})
    return sorted(out, key=lambda x: x["total_usd"])


def _fmt_time(t: str | None) -> str:
    return (t or "")[:16]


def search(trip: dict, outbound: str, ret: str, reg: links.Registry, start_id: int) -> tuple[list[dict], bool]:
    raw = serp.search("google_flights", {
        "departure_id": trip["origin"]["iata"], "arrival_id": trip["destination"]["iata"], "type": 1,
        "outbound_date": outbound, "return_date": ret, "adults": trip["travelers"]}, km=trip_km(trip))
    url = (raw.get("search_metadata") or {}).get("google_flights_url") or links.google_flights(
        trip["origin"]["iata"], trip["destination"]["iata"], outbound, ret, trip["travelers"])
    lid = reg.add(url, f"Google Flights {trip['origin']['iata']}→{trip['destination']['iata']} {outbound}")
    opts = []
    for i, it in enumerate((raw.get("best_flights") or []) + (raw.get("other_flights") or [])):
        legs = it.get("flights") or []
        if not legs or it.get("price") is None:
            continue
        airlines = sorted({l.get("airline", "?") for l in legs})
        opts.append({
            "id": f"F{start_id + len(opts)}", "outbound": outbound, "return": ret,
            "total_usd": round(_total(float(it["price"]), trip["travelers"]), 2),
            "airlines": ", ".join(airlines), "stops": len(legs) - 1,
            "via": [l.get("id") for l in it.get("layovers") or []],
            "duration_min": it.get("total_duration") or sum(l.get("duration", 0) for l in legs),
            "depart_time": _fmt_time(legs[0].get("departure_airport", {}).get("time")),
            "arrive_time": _fmt_time(legs[-1].get("arrival_airport", {}).get("time")),
            "flight_numbers": [l.get("flight_number") for l in legs if l.get("flight_number")],
            "link_id": lid, "best": i < len(raw.get("best_flights") or []),
        })
        if len(opts) >= 8:
            break
    return opts, bool(raw.get("_demo"))
