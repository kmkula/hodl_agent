"""Input sanity checks. They run before any model or API call, so bad input costs nothing."""
from datetime import date, timedelta

from tools import airports

MAX_NIGHTS = 21
MAX_TRAVELERS = 8
HORIZON_DAYS = 330            # Google Flights sells about 11 months out
PACES = ("relaxed", "balanced", "packed")
TIERS = ("budget", "comfort")


class InvalidTrip(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _date(v, name, errors):
    try:
        return date.fromisoformat(str(v).strip())
    except Exception:
        errors.append(f"{name}: use a date like 2027-03-12")
        return None


def _place(v, name, errors):
    if not v or not str(v).strip():
        errors.append(f"{name} is required")
        return None
    res = airports.resolve(str(v)[:80])
    if not res["match"]:
        hint = f" Did you mean: {', '.join(res['suggestions'])}?" if res["suggestions"] else ""
        errors.append(f"{name}: no airport with scheduled flights found for '{str(v)[:40]}'.{hint}")
        return None
    return res["match"]


def trip(form: dict, today: date | None = None) -> dict:
    today = today or date.today()
    e: list[str] = []
    origin = _place(form.get("origin"), "Home airport", e)
    dest = _place(form.get("destination"), "Destination", e)
    if origin and dest and origin["iata"] == dest["iata"]:
        e.append("Destination is the same airport as home")
    elif origin and dest and origin["country"] == dest["country"] and origin["city"] == dest["city"]:
        e.append("Destination is your home city")
    dep = _date(form.get("depart"), "Departure date", e)
    ret = _date(form.get("return"), "Return date", e)
    if dep and dep <= today:
        e.append("Departure date must be in the future")
    if dep and dep > today + timedelta(days=HORIZON_DAYS):
        e.append(f"Departure must be within {HORIZON_DAYS} days (airlines don't sell further out)")
    if dep and ret:
        if ret <= dep:
            e.append("Return must be after departure")
        elif (ret - dep).days > MAX_NIGHTS:
            e.append(f"Trips are limited to {MAX_NIGHTS} nights")
    try:
        travelers = int(form.get("travelers", 1))
        if not 1 <= travelers <= MAX_TRAVELERS:
            raise ValueError
    except (TypeError, ValueError):
        e.append(f"Travelers must be a whole number from 1 to {MAX_TRAVELERS}")
        travelers = 1
    try:
        budget = float(str(form.get("budget_usd", "")).replace(",", "").replace("$", ""))
        if not 1 <= budget <= 500_000:
            raise ValueError
    except (TypeError, ValueError):
        e.append("Budget must be a positive dollar amount (total for the whole trip, all travelers)")
        budget = 0
    pace = form.get("pace") or "balanced"
    tier = form.get("tier") or "budget"
    if pace not in PACES:
        e.append(f"Pace must be one of {PACES}")
    if tier not in TIERS:
        e.append(f"Spending style must be one of {TIERS}")
    if e:
        raise InvalidTrip(e)
    return {"origin": airports.public(origin), "destination": airports.public(dest),
            "depart": dep.isoformat(), "return": ret.isoformat(), "nights": (ret - dep).days,
            "flex": str(form.get("flex", "true")).lower() in ("1", "true", "on", "yes"),
            "travelers": travelers, "budget_usd": round(budget, 2), "pace": pace, "tier": tier,
            "interests": str(form.get("interests") or "")[:300]}


def vibe(form: dict, today: date | None = None) -> dict:
    """Light checks for the 'suggest destinations' step."""
    today = today or date.today()
    e: list[str] = []
    origin = _place(form.get("origin"), "Home airport", e)
    text = str(form.get("vibe") or "").strip()
    if len(text) < 3:
        e.append("Describe the vibe you want (e.g. 'warm, great food, walkable')")
    dep = _date(form.get("depart"), "Departure date", e)
    ret = _date(form.get("return"), "Return date", e)
    if dep and dep <= today:
        e.append("Departure date must be in the future")
    if dep and ret and ret <= dep:
        e.append("Return must be after departure")
    if e:
        raise InvalidTrip(e)
    return {"origin": airports.public(origin), "vibe": text[:300], "depart": dep.isoformat(),
            "return": ret.isoformat(), "budget_usd": form.get("budget_usd"), "travelers": form.get("travelers", 1)}
