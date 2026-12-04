"""Day planner: cluster chosen stops by neighbourhood (one cluster per day), assign clusters to days so
that nothing is scheduled on a day it is closed and day capacity is respected, then order each day's
stops as a short loop from the hotel (nearest-neighbour + 2-opt).

Capacity per day depends on pace and on flight times: the arrival day after an overnight flight is
light, the departure day has a morning only."""
import itertools
from datetime import date, datetime, timedelta

from tools import geo, hours, links

PACE_CAP = {"relaxed": 2, "balanced": 3, "packed": 5}
MAX_DAY_KM = 12.0          # total loop distance before a day is flagged as long
MAX_RADIUS_KM = 4.0        # stops further than this from the day's centre are flagged as spread out


def day_capacities(trip: dict, flight: dict) -> list[dict]:
    cap = PACE_CAP[trip["pace"]]
    start, end = date.fromisoformat(flight["outbound"]), date.fromisoformat(flight["return"])
    try:
        arr = datetime.fromisoformat(flight["arrive_time"])
    except (TypeError, ValueError):
        arr = datetime.combine(start, datetime.min.time()).replace(hour=15)
    out, d = [], start
    while d <= end:
        if d < arr.date():
            c, note = 0, "in transit"
        elif d == arr.date():
            h = arr.hour
            c = max(1, cap - 1) if h < 12 else (1 if h < 17 else 0)
            note = f"arrive {arr:%H:%M}" + (" (overnight flight: light day)" if arr.date() > start else "")
        elif d == end:
            c, note = 1, "departure day: morning only (check return flight time)"
        else:
            c, note = cap, ""
        out.append({"date": d.isoformat(), "capacity": c, "note": note})
        d += timedelta(days=1)
    return out


def _kmeans(points: list[tuple[float, float]], k: int, start: tuple[float, float]) -> list[int]:
    if k <= 1 or len(points) <= 1:
        return [0] * len(points)
    k = min(k, len(points))
    cents = [max(points, key=lambda p: geo.km(p, start))]          # deterministic farthest-point init
    while len(cents) < k:
        cents.append(max(points, key=lambda p: min(geo.km(p, c) for c in cents)))
    lab = [0] * len(points)
    for _ in range(20):
        new = [min(range(k), key=lambda j: geo.km(p, cents[j])) for p in points]
        if new == lab and _ > 0:
            break
        lab = new
        for j in range(k):
            mem = [points[i] for i in range(len(points)) if lab[i] == j]
            if mem:
                cents[j] = geo.centroid(mem)
    return lab


def _order(stops: list[dict], hotel: tuple[float, float]) -> list[dict]:
    if len(stops) <= 1:
        return stops
    left, route, cur = list(stops), [], hotel
    while left:
        nxt = min(left, key=lambda s: geo.km(cur, (s["lat"], s["lon"])))
        route.append(nxt)
        left.remove(nxt)
        cur = (nxt["lat"], nxt["lon"])

    def length(r):
        pts = [hotel] + [(s["lat"], s["lon"]) for s in r] + [hotel]
        return sum(geo.km(a, b) for a, b in zip(pts, pts[1:]))

    improved = True
    while improved:                                                    # 2-opt
        improved = False
        for i, j in itertools.combinations(range(len(route)), 2):
            cand = route[:i] + route[i:j + 1][::-1] + route[j + 1:]
            if length(cand) < length(route) - 1e-6:
                route, improved = cand, True
    return route


def _spread(stops: list[dict]) -> float:
    if len(stops) < 2:
        return 0.0
    c = geo.centroid([(a["lat"], a["lon"]) for a in stops])
    return sum(geo.km(c, (a["lat"], a["lon"])) for a in stops) + 2 * max(geo.km(c, (a["lat"], a["lon"])) for a in stops)


def _compact(by_day: dict, cap: dict, status: dict, rounds: int = 50):
    """Local search after the repair step: move a stop to another day, or swap two stops between days,
    whenever that makes the days more compact. Never onto a closed day, never over capacity."""
    def ok(a, d):
        return status[(a["id"], d)]["status"] != "closed"

    days = list(by_day)
    for _ in range(rounds):
        best, best_gain = None, 1e-6
        for i, d1 in enumerate(days):
            for a in by_day[d1]:
                for d2 in days:
                    if d2 == d1:
                        continue
                    base = _spread(by_day[d1]) + _spread(by_day[d2])
                    rest1 = [x for x in by_day[d1] if x is not a]
                    if len(by_day[d2]) < cap[d2] and ok(a, d2):                       # move
                        gain = base - _spread(rest1) - _spread(by_day[d2] + [a])
                        if gain > best_gain:
                            best, best_gain = ("move", d1, a, d2, None), gain
                    for b in by_day[d2]:                                              # swap
                        if days.index(d2) < i or not (ok(a, d2) and ok(b, d1)):
                            continue
                        rest2 = [x for x in by_day[d2] if x is not b]
                        gain = base - _spread(rest1 + [b]) - _spread(rest2 + [a])
                        if gain > best_gain:
                            best, best_gain = ("swap", d1, a, d2, b), gain
        if not best:
            return
        kind, d1, a, d2, b = best
        by_day[d1].remove(a)
        by_day[d2].append(a)
        if kind == "swap":
            by_day[d2].remove(b)
            by_day[d1].append(b)


def plan(trip: dict, flight: dict, hotel: dict, acts: list[dict], eats: list[dict], hol: dict[str, str],
         reg: links.Registry) -> dict:
    days = day_capacities(trip, flight)
    usable = [d for d in days if d["capacity"] > 0]
    total_cap = sum(d["capacity"] for d in usable)
    unscheduled = []
    if len(acts) > total_cap:
        # keep the stops closest to the hotel's side of town; report the rest
        acts = sorted(acts, key=lambda a: geo.km((hotel["lat"], hotel["lon"]), (a["lat"], a["lon"])))
        unscheduled = [{"id": a["id"], "name": a["name"], "why": "over the trip's capacity at this pace"} for a in acts[total_cap:]]
        acts = acts[:total_cap]
    H = (hotel["lat"], hotel["lon"])
    pts = [(a["lat"], a["lon"]) for a in acts]
    k = min(len(usable), max(1, len(acts)))
    lab = _kmeans(pts, k, H) if acts else []
    clusters = [[a for a, l in zip(acts, lab) if l == j] for j in range(k)]
    status = {(a["id"], d["date"]): hours.status_on(a, d["date"], hol) for a in acts for d in usable}

    def cost(assign):  # assign[j] = index into usable for cluster j
        c = 0.0
        for j, di in enumerate(assign):
            d = usable[di]
            c += 4 * max(0, len(clusters[j]) - d["capacity"])
            c += sum(10 for a in clusters[j] if status[(a["id"], d["date"])]["status"] == "closed")
            c += sum(1 for a in clusters[j] if status[(a["id"], d["date"])]["status"] == "check")
        return c

    idx = list(range(len(usable)))
    if k <= 7 and len(usable) <= 8:
        best = min(itertools.permutations(idx, k), key=cost)
    else:   # greedy: biggest cluster to the roomiest compatible day
        best, used = [None] * k, set()
        for j in sorted(range(k), key=lambda j: -len(clusters[j])):
            di = min((i for i in idx if i not in used), key=lambda i: cost([i if jj == j else 0 for jj in range(k)]))
            best[j] = di
            used.add(di)
    by_day = {usable[di]["date"]: list(clusters[j]) for j, di in enumerate(best)}
    for d in usable:
        by_day.setdefault(d["date"], [])

    # repair: move stops off closed days / over-full days to the nearest day that is open and has room
    cap = {d["date"]: d["capacity"] for d in usable}
    for _ in range(3):
        for dd in list(by_day):
            for a in list(by_day[dd]):
                bad = status[(a["id"], dd)]["status"] == "closed" or len(by_day[dd]) > cap[dd]
                if not bad:
                    continue
                options = [o for o in by_day if o != dd and len(by_day[o]) < cap[o]
                           and status[(a["id"], o)]["status"] != "closed"]
                if options:
                    tgt = min(options, key=lambda o: min([geo.km((a["lat"], a["lon"]), (b["lat"], b["lon"]))
                                                          for b in by_day[o]] or [geo.km((a["lat"], a["lon"]), H)]))
                    by_day[dd].remove(a)
                    by_day[tgt].append(a)
    for dd in list(by_day):
        for a in list(by_day[dd]):
            if status[(a["id"], dd)]["status"] == "closed":
                by_day[dd].remove(a)
                unscheduled.append({"id": a["id"], "name": a["name"],
                                    "why": "closed on every remaining day with room: " + status[(a["id"], dd)]["why"]})

    _compact(by_day, cap, status)

    used_eats, out_days = set(), []
    for d in days:
        stops = _order(by_day.get(d["date"], []), H)
        pts = [H] + [(s["lat"], s["lon"]) for s in stops] + ([H] if stops else [])
        legs = [round(geo.km(a, b), 2) for a, b in zip(pts, pts[1:])]
        flags = []
        if sum(legs) > MAX_DAY_KM:
            flags.append(f"long day: {sum(legs):.1f} km loop")
        if stops:
            c = geo.centroid([(s["lat"], s["lon"]) for s in stops])
            spread = max(geo.km(c, (s["lat"], s["lon"])) for s in stops)
            if spread > MAX_RADIUS_KM:
                flags.append(f"spread out: a stop is {spread:.1f} km from the day's centre")
        if d["date"] in hol:
            flags.append(f"public holiday: {hol[d['date']]}")
        dinner = None
        if stops and eats:
            last = (stops[-1]["lat"], stops[-1]["lon"])
            cands = [e for e in eats if e["id"] not in used_eats and geo.km(last, (e["lat"], e["lon"])) <= 1.5]
            if cands:
                dinner = min(cands, key=lambda e: geo.km(last, (e["lat"], e["lon"])))
                used_eats.add(dinner["id"])
        out_days.append({
            "date": d["date"], "weekday": date.fromisoformat(d["date"]).strftime("%a"), "capacity": d["capacity"],
            "note": d["note"], "flags": flags,
            "stops": [{"id": s["id"], "name": s["name"], "district": s.get("district", ""), "hours": s.get("hours", ""),
                       "fee_usd": s.get("fee_usd"), "open_status": status[(s["id"], d["date"])]["status"],
                       "open_why": status[(s["id"], d["date"])]["why"],
                       "leg_km": legs[i], "leg_min": geo.leg_minutes(legs[i]),
                       "map_link_id": s.get("map_link_id"), "info_link_id": s.get("info_link_id")}
                      for i, s in enumerate(stops)],
            "return_to_hotel_km": legs[-1] if stops else 0, "loop_km": round(sum(legs), 1),
            "travel_min": sum(geo.leg_minutes(x) for x in legs),
            "route_link_id": reg.add(links.google_route(pts), f"Walking route {d['date']}") if stops else None,
            "dinner": {"id": dinner["id"], "name": dinner["name"], "district": dinner.get("district", ""),
                       "map_link_id": dinner.get("map_link_id"), "info_link_id": dinner.get("info_link_id")} if dinner else None,
        })
    return {"days": out_days, "unscheduled": unscheduled,
            "closed_conflicts": sum(1 for d in out_days for s in d["stops"] if s["open_status"] == "closed")}
