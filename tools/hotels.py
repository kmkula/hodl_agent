"""Hotels via SerpAPI Google Hotels. Prices are per room; rooms = ceil(travelers / 2)."""
import math
from datetime import date

from tools import budget, geo, links, serp


def rooms_for(travelers: int) -> int:
    return max(1, math.ceil(travelers / 2))


def search(trip: dict, check_in: str, check_out: str, center: tuple[float, float], sort: str,
           max_total_usd: float | None, reg: links.Registry, start_id: int) -> tuple[list[dict], bool]:
    nights = (date.fromisoformat(check_out) - date.fromisoformat(check_in)).days
    rooms = rooms_for(trip["travelers"])
    params = {"q": f"hotels in {trip['destination']['city']}", "check_in_date": check_in, "check_out_date": check_out,
              "adults": min(trip["travelers"], 2), "sort_by": 3 if sort == "price" else 8,
              "rating": 7}            # guest rating 3.5+: cheapest-first otherwise surfaces the worst places
    if max_total_usd:
        params["max_price"] = max(20, int(max_total_usd / max(nights, 1) / rooms))
    if serp.mode() == "demo":
        params["_cost_level"] = budget.cost_level(trip["destination"]["country"])
    raw = serp.search("google_hotels", params, center=center)
    opts = []
    for p in raw.get("properties") or []:
        gps = p.get("gps_coordinates") or {}
        nightly = (p.get("rate_per_night") or {}).get("extracted_lowest")
        total = (p.get("total_rate") or {}).get("extracted_lowest")
        if total is None and nightly is not None:
            total = nightly * nights
        if total is None or not gps.get("latitude"):
            continue
        if p.get("overall_rating") is not None and float(p["overall_rating"]) < 3.5:
            continue                  # demo data and any result that slipped past the filter
        pt = (float(gps["latitude"]), float(gps["longitude"]))
        lid = reg.add(links.google_hotel(p.get("name", "hotel"), trip["destination"]["city"], check_in, check_out),
                      f"{p.get('name', 'Hotel')[:50]} on Google Hotels")
        opts.append({
            "id": f"H{start_id + len(opts)}", "name": str(p.get("name", "?"))[:90], "check_in": check_in,
            "check_out": check_out, "nights": nights, "rooms": rooms,
            "total_usd": round(float(total) * rooms, 2), "nightly_usd": round(float(total) / max(nights, 1), 2),
            "stars": p.get("extracted_hotel_class") or p.get("hotel_class"), "rating": p.get("overall_rating"),
            "reviews": p.get("reviews"), "location_rating": p.get("location_rating"),
            "lat": pt[0], "lon": pt[1], "km_to_center": round(geo.km(pt, center), 1),
            "amenities": (p.get("amenities") or [])[:5], "link_id": lid,
        })
        if len(opts) >= 10:
            break
    return opts, bool(raw.get("_demo"))
