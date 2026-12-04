"""The ledger: every total, gap and saving is computed here, never by the model."""
import csv
import os
import re

import net

PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "daily_costs.csv")
DEFAULT = {"currency": "USD", "budget": 45.0, "comfort": 90.0}
COSTS = {}
with open(PATH, encoding="utf-8") as f:
    for r in csv.DictReader(f):
        COSTS[r["country"]] = {"currency": r["currency"], "budget": float(r["food_transit_budget_usd"]),
                               "comfort": float(r["food_transit_comfort_usd"])}

def daily(country: str) -> dict:
    return COSTS.get(country, DEFAULT)


def cost_level(country: str) -> float:
    return daily(country)["comfort"] / COSTS["US"]["comfort"]


# ---------------------------------------------------------------- currencies
# Local currency by country (ISO 3166 -> ISO 4217). Wikivoyage writes prices in the local currency, so a bare
# number or an ambiguous sign ("$", "¥", "kr", "pesos") is read in the destination's currency, never assumed USD.
COUNTRY_CURRENCY = {
    **{c: "EUR" for c in "AT BE HR CY EE FI FR DE GR IE IT LV LT LU MT NL PT SK SI ES ME XK AD MC SM VA BG RE YT "
                         "GF MQ GP BL MF PM".split()},
    "GB": "GBP", "IM": "GBP", "JE": "GBP", "GG": "GBP", "GI": "GIP", "CH": "CHF", "LI": "CHF", "NO": "NOK",
    "SE": "SEK", "DK": "DKK", "GL": "DKK", "FO": "DKK", "IS": "ISK", "PL": "PLN", "CZ": "CZK", "HU": "HUF",
    "RO": "RON", "RS": "RSD", "BA": "BAM", "MK": "MKD", "AL": "ALL", "MD": "MDL", "UA": "UAH", "BY": "BYN",
    "RU": "RUB", "GE": "GEL", "AM": "AMD", "AZ": "AZN", "TR": "TRY",
    "AE": "AED", "SA": "SAR", "QA": "QAR", "BH": "BHD", "KW": "KWD", "OM": "OMR", "JO": "JOD", "LB": "LBP",
    "IL": "ILS", "PS": "ILS", "EG": "EGP", "IQ": "IQD", "IR": "IRR", "YE": "YER", "SY": "SYP",
    "MA": "MAD", "DZ": "DZD", "TN": "TND", "LY": "LYD", "ZA": "ZAR", "KE": "KES", "TZ": "TZS", "UG": "UGX",
    "RW": "RWF", "ET": "ETB", "NG": "NGN", "GH": "GHS", "SN": "XOF", "CI": "XOF", "BJ": "XOF", "TG": "XOF",
    "ML": "XOF", "BF": "XOF", "CM": "XAF", "GA": "XAF", "NA": "NAD", "BW": "BWP", "ZM": "ZMW", "ZW": "ZWG",
    "MU": "MUR", "SC": "SCR", "MG": "MGA", "MZ": "MZN", "CV": "CVE", "MW": "MWK", "AO": "AOA", "SZ": "SZL",
    "LS": "LSL", "GM": "GMD", "SL": "SLE", "DJ": "DJF", "SD": "SDG",
    "JP": "JPY", "KR": "KRW", "CN": "CNY", "HK": "HKD", "MO": "MOP", "TW": "TWD", "SG": "SGD", "MY": "MYR",
    "TH": "THB", "VN": "VND", "KH": "KHR", "LA": "LAK", "MM": "MMK", "ID": "IDR", "PH": "PHP", "IN": "INR",
    "LK": "LKR", "NP": "NPR", "BD": "BDT", "PK": "PKR", "MV": "MVR", "BT": "BTN", "MN": "MNT", "KZ": "KZT",
    "UZ": "UZS", "KG": "KGS", "TJ": "TJS", "TM": "TMT", "AF": "AFN", "BN": "BND", "TL": "USD",
    "AU": "AUD", "NZ": "NZD", "FJ": "FJD", "PF": "XPF", "NC": "XPF", "WS": "WST", "TO": "TOP", "VU": "VUV",
    "PG": "PGK", "SB": "SBD", "GU": "USD", "MP": "USD", "PW": "USD", "FM": "USD", "MH": "USD", "AS": "USD",
    "US": "USD", "CA": "CAD", "MX": "MXN", "GT": "GTQ", "BZ": "BZD", "HN": "HNL", "SV": "USD", "NI": "NIO",
    "CR": "CRC", "PA": "USD", "CU": "CUP", "JM": "JMD", "HT": "HTG", "DO": "DOP", "PR": "USD", "BS": "BSD",
    "BB": "BBD", "TT": "TTD", "AG": "XCD", "LC": "XCD", "GD": "XCD", "VC": "XCD", "KN": "XCD", "DM": "XCD",
    "AI": "XCD", "MS": "XCD", "AW": "AWG", "CW": "XCG", "SX": "XCG", "BQ": "USD", "KY": "KYD", "BM": "BMD",
    "TC": "USD", "VG": "USD", "VI": "USD", "CO": "COP", "VE": "USD", "EC": "USD", "PE": "PEN", "BO": "BOB",
    "CL": "CLP", "AR": "ARS", "UY": "UYU", "PY": "PYG", "BR": "BRL", "GY": "GYD", "SR": "SRD",
}
# currencies written with a plain "$" locally (Mexico City "$50" = 50 pesos, Bogotá "$20.000" = 20,000 pesos)
DOLLAR_SIGN = set("USD CAD AUD NZD SGD HKD TWD MXN ARS CLP COP UYU DOP CUP BSD BBD BZD BMD BND FJD GYD JMD KYD LRD "
                  "NAD SBD SRD TTD XCD WST TOP MOP".split())
FIAT = set(COUNTRY_CURRENCY.values()) | {"USD", "BGN", "CNH"}

# Prefix signs, longest first. None = depends on the country (see _contextual).
_PREFIX = [("us$", "USD"), ("u$s", "USD"), ("cop$", "COP"), ("col$", "COP"), ("clp$", "CLP"), ("ar$", "ARS"),
           ("mn$", "MXN"), ("m$", "MXN"), ("$u", "UYU"), ("j$", "JMD"), ("tt$", "TTD"), ("ec$", "XCD"),
           ("ci$", "KYD"), ("bds$", "BBD"), ("fj$", "FJD"), ("b$", "BSD"), ("nt$", "TWD"), ("hk$", "HKD"), ("s$", "SGD"), ("au$", "AUD"),
           ("a$", "AUD"), ("ca$", "CAD"), ("c$", None), ("nz$", "NZD"), ("mx$", "MXN"), ("rd$", "DOP"),
           ("r$", "BRL"), ("e£", "EGP"), ("s/.", "PEN"), ("s/", "PEN"), ("rs.", None), ("rs", None),
           ("rp", "IDR"), ("rm", "MYR"), ("ksh", "KES"), ("tsh", "TZS"), ("ush", "UGX"), ("le", "EGP"),
           ("€", "EUR"), ("£", None), ("¥", None), ("円", "JPY"), ("₩", "KRW"), ("₹", "INR"), ("฿", "THB"),
           ("₺", "TRY"), ("₫", "VND"), ("₱", "PHP"), ("₪", "ILS"), ("₴", "UAH"), ("₦", "NGN"), ("₡", "CRC"),
           ("₭", "LAK"), ("₸", "KZT"), ("₾", "GEL"), ("₼", "AZN"), ("៛", "KHR"), ("$", None)]
# Suffix words/signs after the number. None = depends on the country.
_SUFFIX = {"€": "EUR", "euro": "EUR", "euros": "EUR", "yen": "JPY", "円": "JPY", "yuan": "CNY", "rmb": "CNY",
           "元": "CNY", "baht": "THB", "฿": "THB", "reais": "BRL", "won": "KRW", "dong": "VND", "đ": "VND",
           "₫": "VND", "lira": None, "tl": "TRY", "zł": "PLN", "zloty": "PLN", "zlotys": "PLN", "ft": "HUF",
           "forint": "HUF", "kč": "CZK", "kc": "CZK", "korun": "CZK", "lei": "RON", "leu": "RON", "lev": "BGN",
           "leva": "BGN", "rand": "ZAR", "ringgit": "MYR", "rupiah": "IDR", "soles": "PEN", "sol": "PEN",
           "colones": "CRC", "quetzales": "GTQ", "quetzal": "GTQ", "kip": "LAK", "riel": "KHR", "kyat": "MMK",
           "lari": "GEL", "dram": "AMD", "manat": "AZN", "shekel": "ILS", "shekels": "ILS", "nis": "ILS",
           "hryvnia": "UAH", "naira": "NGN", "cedi": "GHS", "cedis": "GHS", "kr": None, "kronor": None,
           "kroner": None, "krona": None, "krónur": "ISK", "pesos": None, "peso": None, "rupees": None,
           "rupee": None, "dirham": None, "dirhams": None, "dh": "MAD", "dhs": "AED", "dinar": None,
           "dinars": None, "francs": None, "franc": None, "chf": "CHF", "pounds": None, "pound": None,
           "dollars": None, "dollar": None, "bs": None, "bs.": None, "rs": None, "£": None, "¥": None}


def _contextual(sign: str, local: str) -> str | None:
    """Currency for a sign or word whose meaning depends on the country."""
    s = sign.lower()
    if s in ("$", "dollars", "dollar", "c$"):
        if s == "c$":
            return "NIO" if local == "NIO" else "CAD"
        return local if local in DOLLAR_SIGN else "USD"
    if s in ("¥",):
        return "CNY" if local == "CNY" else "JPY"
    if s in ("£", "pounds", "pound"):
        return {"EGP": "EGP", "GIP": "GIP", "LBP": "LBP", "SYP": "SYP", "SDG": "SDG"}.get(local, "GBP")
    if s in ("kr", "kronor", "kroner", "krona"):
        return local if local in ("SEK", "NOK", "DKK", "ISK") else None
    if s in ("pesos", "peso"):
        return local if local in ("MXN", "ARS", "CLP", "COP", "UYU", "DOP", "CUP", "PHP") else None
    if s in ("rupees", "rupee", "rs", "rs."):
        return local if local in ("INR", "LKR", "NPR", "PKR", "MUR", "SCR") else "INR"
    if s in ("dirham", "dirhams"):
        return local if local in ("AED", "MAD") else None
    if s in ("dinar", "dinars"):
        return local if local in ("JOD", "KWD", "BHD", "TND", "DZD", "IQD", "LYD", "RSD", "MKD") else None
    if s in ("francs", "franc"):
        return local if local in ("CHF", "XOF", "XAF", "XPF", "DJF", "RWF") else "CHF"
    if s == "lira":
        return "LBP" if local == "LBP" else "TRY"
    if s in ("bs", "bs."):
        return local if local in ("BOB", "VES") else None
    return None


def currency_of(country: str) -> str:
    return COUNTRY_CURRENCY.get(country) or daily(country)["currency"]


_RATES: dict = {}


def _rates() -> dict:
    """Units of each currency per 1 USD, ~200 currencies in one call (Frankfurter v2, central-bank sources).
    Falls back to Frankfurter v1 (ECB, ~30 currencies) if v2 is unavailable."""
    if _RATES.get("at", 0) > 0:
        return _RATES["q"]
    q = {}
    try:
        r = net.get_json("https://api.frankfurter.dev/v2/rates", {"base": "USD"}, ttl=24 * 3600)
        q = {x["quote"]: float(x["rate"]) for x in r if x.get("rate")}
    except Exception:
        try:
            r = net.get_json("https://api.frankfurter.dev/v1/latest", {"base": "USD"}, ttl=24 * 3600)
            q = {k: float(v) for k, v in r.get("rates", {}).items()}
        except Exception:
            q = {}
    q["USD"] = 1.0
    if len(q) > 1:
        _RATES.update(at=1, q=q)
    return q


def usd_rate(cur: str) -> float | None:
    """USD per 1 unit of `cur`. None if the currency can't be converted."""
    cur = (cur or "").upper()
    if cur == "USD":
        return 1.0
    per_usd = _rates().get(cur)
    return 1.0 / per_usd if per_usd else None


# A number, with thousands groups ("1,500" "50.000" "1 500" "25'000") and an optional 1-2 digit decimal part.
# A separator followed by exactly three digits is a thousands separator in every convention Wikivoyage uses.
_NUM = r"\d{1,3}(?:[.,'   ]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d+(?:[.,]\d{1,2})?(?!\d)"
_PRE_RE = "|".join(re.escape(p) for p, _ in sorted(_PREFIX, key=lambda x: -len(x[0])))   # longest first
_SUF_RE = "|".join(sorted((re.escape(k) for k in _SUFFIX), key=len, reverse=True))
_AMT = re.compile(rf"(?:(?<![a-z])({_PRE_RE})\s?)?({_NUM})(?:\s?({_SUF_RE}|[a-z]{{3}})(?![a-z]))?", re.I)
MAX_PLAUSIBLE_FEE_USD = 400      # an "entry fee" above this per person is almost certainly a misparse


def _number(s: str) -> float:
    s = s.replace(" ", " ").replace(" ", " ")
    m = re.match(r"^(.*?)(?:[.,](\d{1,2}))?$", s)
    whole, dec = m.group(1), m.group(2)
    if re.fullmatch(r"\d{1,3}([.,' ]\d{3})+", whole):
        whole = re.sub(r"[.,' ]", "", whole)
    return float(whole + ("." + dec if dec else ""))


def _currency(pre: str | None, post: str | None, local: str) -> str | None:
    if pre:
        code = dict(_PREFIX)[pre.lower()]
        if pre.lower() == "le" and local != "EGP":
            return None                                      # "le" is only Egyptian pounds in Egypt
        return code or _contextual(pre, local)
    if post:
        p = post.lower()
        if p in _SUFFIX:
            return _SUFFIX[p] or _contextual(p, local)
        return p.upper() if p.upper() in FIAT else None
    return local


_FREE_RE = re.compile(r"\bfree\b|\bgratis\b|no charge")
_GROUP_RE = re.compile(r"\b(child|children|kids?|infants?|bab(y|ies)|toddlers?|minors?|youths?|teens?|students?|seniors?|"
                       r"pensioners?|under|ages?|aged|residents?|citizens?|members?|locals?|disabled|"
                       r"mon|tue|wed|thu|fri|sat|sun|first|last|days?|evenings?|nights?|after|before)")


def _free_for_some(t: str) -> bool:
    """True if every "free" in the text is qualified ("kids under 12 free", "free on Sundays"): adults still pay."""
    clauses = [c for c in re.split(r"[,;/()]|\band\b(?=\s*[a-z]+\s+free)", t) if _FREE_RE.search(c)]
    return bool(clauses) and all(_GROUP_RE.search(c) for c in clauses)


def parse_fee(text: str, country: str) -> dict:
    """Admission text like '€15, students €7.50', '$50 (pesos)', 'Rp 25.000' or 'Free' -> per-adult fee in USD
    (the first adult price), converted from the destination's own currency."""
    t = (text or "").strip().lower()
    if not t:
        return {"usd": None, "basis": "unknown"}
    local = currency_of(country)
    cands = []
    for m in _AMT.finditer(t):
        pre, num, post = m.group(1), m.group(2), m.group(3)
        if post and post.lower() not in _SUFFIX and post.upper() not in FIAT:
            post = None                                      # "10 min", "65 and over": a word, not a currency
        before = t[max(0, m.start() - 8):m.start()]
        after = t[m.end(2):m.end(2) + 4]
        if re.search(r"[:\d]$|[-–]\s?$", before) or re.match(r"\s?(:|[-–]\s?\d)", after):
            continue        # part of a time (10:00) or a range (13-25)
        if not (pre or post) and (re.match(r"\s?(am|pm|h\b|min|year|yr|km|m\b|%|\+|st\b|nd\b|rd\b|th\b)", after)
                                  or re.search(r"(ages?|under|over|aged|no\.?|#)\s*$", before)):
            continue
        if not (pre or post) and " " in num:
            continue        # "1 500" without a currency is too ambiguous
        cur = _currency(pre, post, local)
        if cur is None:
            continue        # a sign whose currency can't be known here (e.g. "kr" outside the Nordics)
        cands.append((m, cur, bool(pre or post)))
    cands.sort(key=lambda c: not c[2])                       # explicit currency first (stable)
    explicit = bool(cands and cands[0][2])
    if re.search(r"\bfree\b|\bgratis\b|no charge", t) and not explicit and not (cands and _free_for_some(t)):
        return {"usd": 0.0, "basis": "free"}
    if not cands:
        return {"usd": None, "basis": "unknown"}
    m, cur, _ = cands[0]
    amount = _number(m.group(2))
    rate = usd_rate(cur)
    if rate is None:
        return {"usd": None, "basis": f"unconverted {amount:g} {cur}"}
    usd = round(amount * rate, 2)
    if usd > MAX_PLAUSIBLE_FEE_USD:
        return {"usd": None, "basis": f"implausible {amount:g} {cur}"}
    return {"usd": usd, "basis": f"{amount:g} {cur}"}


def ledger(trip: dict, flight: dict, hotel: dict, activities: list[dict]) -> dict:
    t = trip["travelers"]
    days = trip_days(flight)
    d = daily(trip["destination"]["country"])[trip["tier"]]
    paid = [a for a in activities if a.get("fee_usd")]
    unknown = [a["name"] for a in activities if a.get("fee_usd") is None]
    fees = round(sum(a["fee_usd"] for a in paid) * t, 2)
    lines = [
        {"item": f"Flights: {flight['airlines']}, round trip, {t} traveler(s)", "usd": flight["total_usd"], "source": "Google Flights via SerpAPI"},
        {"item": f"Hotel: {hotel['name']}, {hotel['nights']} night(s) x {hotel['rooms']} room(s)", "usd": hotel["total_usd"], "source": "Google Hotels via SerpAPI"},
        {"item": f"Entry fees: {len(paid)} paid stop(s) x {t}", "usd": fees, "source": "Wikivoyage listings, Frankfurter FX"},
        {"item": f"Food & local transport: ${d:.0f}/person/day x {t} x {days} day(s) ({trip['tier']})",
         "usd": round(d * t * days, 2), "source": "estimate (country table)"},
    ]
    total = round(sum(l["usd"] for l in lines), 2)
    gap = round(total - trip["budget_usd"], 2)
    return {"lines": lines, "total_usd": total, "budget_usd": trip["budget_usd"], "gap_usd": gap,
            "status": "within_budget" if gap <= 0 else "over_budget", "unknown_fees": unknown,
            "daily_per_person_usd": d}


def trip_days(flight: dict) -> int:
    from datetime import date
    return (date.fromisoformat(flight["return"]) - date.fromisoformat(flight["outbound"])).days + 1


def dates_match(h: dict, f: dict) -> bool:
    """Hotel stay fits the flight: out on the return date, in on the outbound or (overnight) arrival date."""
    return h["check_out"] == f["return"] and h["check_in"] in (f["outbound"], (f.get("arrive_time") or "")[:10])


def levers(trip: dict, flight: dict, hotel: dict, activities: list[dict], flights: dict, hotels: dict,
           calendar: list[dict]) -> list[dict]:
    """Savings from searched options, plus explicitly labeled estimates that need repricing."""
    out = []
    same_dates = [h for h in hotels.values() if dates_match(h, flight)]
    for f in flights.values():
        if f["total_usd"] >= flight["total_usd"] - 1:
            continue
        if (f["outbound"], f["return"]) == (flight["outbound"], flight["return"]):
            out.append({"lever": "cheaper_flight", "saves_usd": round(flight["total_usd"] - f["total_usd"], 2),
                        "detail": f"{f['id']}: {f['airlines']}, {f['stops']} stop(s), same dates", "ids": [f["id"]]})
        else:
            h2 = [h for h in hotels.values() if dates_match(h, f)]
            if h2:
                hb = min(h2, key=lambda h: h["total_usd"])
                s = flight["total_usd"] + hotel["total_usd"] - f["total_usd"] - hb["total_usd"]
                if s > 1:
                    out.append({"lever": "shift_dates", "saves_usd": round(s, 2), "ids": [f["id"], hb["id"]],
                                "detail": f"Fly {f['outbound']} to {f['return']} ({f['id']}) and stay at {hb['name']} ({hb['id']})"})
            else:
                out.append({"lever": "shift_dates", "saves_usd": round(flight["total_usd"] - f["total_usd"], 2),
                            "ids": [f["id"]], "detail": f"Fly {f['outbound']} to {f['return']} ({f['id']}); flight saving only, hotel for those dates not searched yet"})
    cheaper_cal = [c for c in calendar if c["total_usd"] < flight["total_usd"] - 1
                   and not any((f["outbound"], f["return"]) == (c["outbound"], c["return"]) for f in flights.values())]
    if cheaper_cal:
        c = min(cheaper_cal, key=lambda c: c["total_usd"])
        out.append({"lever": "shift_dates", "saves_usd": round(flight["total_usd"] - c["total_usd"], 2), "ids": [],
                    "detail": f"Calendar shows {c['outbound']} to {c['return']} is cheaper to fly; search that window to confirm"})
    for h in same_dates:
        if h["total_usd"] < hotel["total_usd"] - 1:
            out.append({"lever": "cheaper_hotel", "saves_usd": round(hotel["total_usd"] - h["total_usd"], 2),
                        "ids": [h["id"]], "detail": f"{h['id']}: {h['name']}, rating {h['rating']}, {h['km_to_center']} km from center"})
    fees = sum(a.get("fee_usd") or 0 for a in activities) * trip["travelers"]
    if fees > 0:
        out.append({"lever": "free_activities", "saves_usd": round(fees, 2), "ids": [],
                    "detail": "Swap paid entries for free sights (viewpoints, churches, parks, markets)"})
    if trip["tier"] == "comfort":
        dd = daily(trip["destination"]["country"])
        out.append({"lever": "budget_food", "saves_usd": round((dd["comfort"] - dd["budget"]) * trip["travelers"] * trip_days(flight), 2),
                    "ids": [], "detail": "Eat at markets/casual places instead of sit-down restaurants"})
    if hotel["nights"] > 1 and trip.get("flex"):
        # only when the flex window allows flying home a day earlier; the flight for that date isn't priced yet
        from datetime import date, timedelta
        earlier = (date.fromisoformat(flight["return"]) - timedelta(days=1)).isoformat()
        if abs((date.fromisoformat(earlier) - date.fromisoformat(trip["return"])).days) <= 2:
            s = hotel["total_usd"] / hotel["nights"] + daily(trip["destination"]["country"])[trip["tier"]] * trip["travelers"]
            out.append({"lever": "one_fewer_night", "saves_usd": round(s, 2), "ids": [], "estimate": True,
                        "detail": f"Fly home a day earlier ({earlier}): estimated hotel and daily-cost savings; "
                                  "reprice flights, hotel and the all-in trip to confirm"})
    best = {}
    for l in out:   # keep the best of each kind, then rank by $ saved
        if l["lever"] not in best or l["saves_usd"] > best[l["lever"]]["saves_usd"]:
            best[l["lever"]] = l
    return sorted(best.values(), key=lambda l: -l["saves_usd"])


def floor(trip: dict, flights: dict, hotels: dict) -> dict | None:
    """Cheapest possible all-in cost from what was searched: cheapest matching flight + hotel, budget-tier
    food and transport, free sights only. If this exceeds the budget, no lever can make the trip fit."""
    best = None
    per_day = daily(trip["destination"]["country"])["budget"] * trip["travelers"]
    for f in flights.values():
        for h in hotels.values():
            if dates_match(h, f):
                usd = f["total_usd"] + h["total_usd"] + per_day * trip_days(f)
                if best is None or usd < best["usd"]:
                    best = {"usd": round(usd, 2), "flight_id": f["id"], "hotel_id": h["id"]}
    if best:
        best["feasible"] = best["usd"] <= trip["budget_usd"]
    return best

