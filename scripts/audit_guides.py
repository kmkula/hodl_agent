"""Audit: does every airport's city name lead to a usable Wikivoyage guide?

For each airport in data/airports.csv (large airports by default; --all adds medium ones) it checks the city
title against Wikivoyage, 50 titles per API call, and reports:
  MISSING   no page with that title (the run-time search fallback may still find one)
  DISAMBIG  a disambiguation page (the run-time resolver picks the entry nearest the airport)
  FAR       the guide's coordinates are more than 150 km from the airport (probably the wrong place)
It changes nothing; use the output to extend CITY_FIX / ALIAS in tools/airports.py.

    .venv/bin/python scripts/audit_guides.py [--all]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests  # noqa: E402

from tools import airports, geo  # noqa: E402

API = "https://en.wikivoyage.org/w/api.php"
UA = {"User-Agent": "AllIn-trip-planner/0.1 (student project; generic client)"}


def batch(titles):
    for attempt in range(8):
        r = requests.get(API, params={"action": "query", "prop": "pageprops|coordinates", "ppprop": "disambiguation",
                                      "redirects": 1, "format": "json", "formatversion": 2, "colimit": "max",
                                      "titles": "|".join(titles)}, headers=UA, timeout=30)
        if r.status_code == 200:
            return r.json()
        ra = r.headers.get("Retry-After", "")
        time.sleep(float(ra) if ra.isdigit() else 10 * (attempt + 1))
    raise RuntimeError(f"Wikivoyage HTTP {r.status_code}")


def main():
    types = {"large_airport"} | ({"medium_airport"} if "--all" in sys.argv else set())
    aps = [a for a in airports._BY_IATA.values() if a.get("type") in types and a.get("city")]
    by_city = {}
    for a in aps:
        by_city.setdefault(a["city"], []).append(a)
    cities = sorted(by_city)
    report = {"MISSING": [], "DISAMBIG": [], "FAR": []}
    for i in range(0, len(cities), 50):
        chunk = cities[i:i + 50]
        q = batch(chunk).get("query", {})
        to = {t: t for t in chunk}
        for m in q.get("normalized", []) + q.get("redirects", []):
            for k, v in list(to.items()):
                if v == m["from"]:
                    to[k] = m["to"]
        pages = {p["title"]: p for p in q.get("pages", [])}
        for c in chunk:
            p = pages.get(to[c], {})
            for a in by_city[c]:
                tag = f"{a['iata']}  {c!r} ({a['country']})"
                if p.get("missing") or not p:
                    report["MISSING"].append(tag)
                elif "disambiguation" in p.get("pageprops", {}):
                    report["DISAMBIG"].append(tag)
                elif p.get("coordinates"):
                    co = p["coordinates"][0]
                    d = geo.km((co["lat"], co["lon"]), (a["lat"], a["lon"]))
                    if d > 150:
                        report["FAR"].append(f"{tag} -> {to[c]} is {d:.0f} km away")
        time.sleep(2.5)
    print(f"Checked {len(aps)} airports ({len(cities)} city names), types: {', '.join(sorted(types))}")
    for k, v in report.items():
        print(f"\n{k} ({len(v)})")
        for line in v:
            print("  " + line)


if __name__ == "__main__":
    main()
