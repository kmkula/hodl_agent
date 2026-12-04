"""One-time calibration with a real SERPAPI_KEY (uses 4 searches of your quota).

1. Is Google Flights `price` the total for all adults or per person?  (adults=1 vs adults=2)
2. Is Google Hotels `total_rate` the whole stay?                        (total vs nightly x nights)
3. Does the price calendar engine answer?

Run:  SERPAPI_KEY=... python scripts/check_serp.py
Then set ALLIN_FLIGHT_PRICE=per_person on the server if step 1 says so (default: total).
"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402
import llm  # noqa: E402

llm._load_dotenv()
from tools import serp  # noqa: E402

db.init()
out = (date.today() + timedelta(days=60)).isoformat()
ret = (date.today() + timedelta(days=64)).isoformat()
base = {"departure_id": "BOS", "arrival_id": "LIS", "type": 1, "outbound_date": out, "return_date": ret}
one = serp.search("google_flights", {**base, "adults": 1})
two = serp.search("google_flights", {**base, "adults": 2})
p1 = min(f["price"] for f in (one.get("best_flights") or []) + (one.get("other_flights") or []) if f.get("price"))
p2 = min(f["price"] for f in (two.get("best_flights") or []) + (two.get("other_flights") or []) if f.get("price"))
print(f"cheapest BOS-LIS {out}..{ret}: 1 adult ${p1}, 2 adults ${p2}  ->  ratio {p2 / p1:.2f}")
print("  => price is", "TOTAL for all adults (keep default)" if p2 / p1 > 1.6 else "PER PERSON: set ALLIN_FLIGHT_PRICE=per_person")
print("  search_metadata.google_flights_url present:", bool((two.get("search_metadata") or {}).get("google_flights_url")))
h = serp.search("google_hotels", {"q": "hotels in Lisbon", "check_in_date": out, "check_out_date": ret, "adults": 2})
for p in (h.get("properties") or [])[:3]:
    n, t = (p.get("rate_per_night") or {}).get("extracted_lowest"), (p.get("total_rate") or {}).get("extracted_lowest")
    print(f"hotel {p.get('name')!r}: nightly {n} total {t}  (4 nights -> expected ~{n and n * 4})")
c = serp.search("google_flights_calendar", {"departure_id": "BOS", "arrival_id": "LIS", "type": 1, "adults": 2,
                                            "date_range_start": out, "date_range_end": ret, "round_trip_days": 4})
print("calendar rows:", len(c.get("prices") or []), (c.get("prices") or [None])[0])
