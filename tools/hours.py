"""Opening-hours check: free-text hours (Wikivoyage / OSM style) -> open / closed / unknown per date,
plus public holidays from Nager.Date. Unknown is never treated as open."""
import re
from datetime import date

import net

DAY_TOKENS = [("monday", 0), ("mon", 0), ("mo", 0), ("tuesday", 1), ("tues", 1), ("tue", 1), ("tu", 1),
              ("wednesday", 2), ("wed", 2), ("we", 2), ("thursday", 3), ("thurs", 3), ("thur", 3), ("thu", 3),
              ("th", 3), ("friday", 4), ("fri", 4), ("fr", 4), ("saturday", 5), ("sat", 5), ("sa", 5),
              ("sunday", 6), ("sun", 6), ("su", 6)]
_DAY = "|".join(t for t, _ in DAY_TOKENS)
_DAYIDX = dict(DAY_TOKENS)
DAY_RE = re.compile(rf"\b({_DAY})s?\.?\b(?:\s*(?:-|to|until|through)\s*\b({_DAY})s?\.?\b)?")
MONTHS = r"\b(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sep(t(ember)?)?|oct(ober)?|nov(ember)?|dec(ember)?)\b"
TIME_RE = re.compile(r"\d{1,2}[:.h]\d{2}|\d{1,2}\s?(am|pm)", re.I)
ALL = set(range(7))


def _span(a: int, b: int | None) -> set[int]:
    if b is None:
        return {a}
    return {(a + i) % 7 for i in range((b - a) % 7 + 1)}


def parse(text: str) -> dict:
    """-> {"week": {0..6: "open"|"closed"|None}, "holiday_closed": bool, "parsed": bool}"""
    t = (text or "").lower().replace("–", "-").replace("—", "-")
    t = re.sub(MONTHS + r"(\s*\d{1,2})?", " ", t)           # seasonal month ranges are ignored
    t = re.sub(r"\((summer|winter|high season|low season)\)", " ", t)
    week: dict[int, str | None] = {d: None for d in range(7)}
    explicit_days = False
    holiday_closed = bool(re.search(r"(closed|off)[^;.]*(public )?holidays?|(public )?holidays?[^;.]*(closed|off)", t))
    for seg in re.split(r"[;.\n]|,(?=\s*(?:closed|except|" + _DAY + r")\b)", t):
        seg = seg.strip()
        if not seg:
            continue
        days: set[int] = set()
        if re.search(r"\b(daily|every ?day|7 days|24/7|24 hours|all week|open all)\b", seg):
            days |= ALL
        if "weekend" in seg and not re.search(r"(closed|except)[^;]*weekend", seg):
            days |= {5, 6}
            explicit_days = True
        if "weekday" in seg and not re.search(r"(closed|except)[^;]*weekday", seg):
            days |= {0, 1, 2, 3, 4}
            explicit_days = True
        closed_part = ""
        m = re.search(r"\b(except|but not|closed|off)\b", seg)
        if m:
            closed_part = seg[m.start():]
            seg_open = seg[:m.start()]
        else:
            seg_open = seg
        for dm in DAY_RE.finditer(seg_open):
            days |= _span(_DAYIDX[dm.group(1)], _DAYIDX.get(dm.group(2)) if dm.group(2) else None)
            explicit_days = True
        closed_days: set[int] = set()
        for dm in DAY_RE.finditer(closed_part):
            closed_days |= _span(_DAYIDX[dm.group(1)], _DAYIDX.get(dm.group(2)) if dm.group(2) else None)
        if closed_part and not closed_days and re.match(r"(closed|off)\b", closed_part) and not TIME_RE.search(seg_open):
            closed_days = set(days)       # "Mon closed" / "Mo off": the days before the keyword
            days = set()
        if not days and TIME_RE.search(seg_open) and not explicit_days:
            days = ALL - closed_days      # "10:00-18:00" with no days = every day
        for d in days:
            if week[d] != "closed":
                week[d] = "open"
        for d in closed_days:
            week[d] = "closed"
    if explicit_days and any(v == "open" for v in week.values()):
        for d in week:                    # listed days are the open ones (OSM convention)
            if week[d] is None:
                week[d] = "closed"
    return {"week": week, "holiday_closed": holiday_closed, "parsed": any(v is not None for v in week.values())}


def holidays(country: str, years: set[int]) -> dict[str, str]:
    out = {}
    for y in sorted(years):
        try:
            for h in net.get_json(f"https://date.nager.at/api/v3/PublicHolidays/{y}/{country}", ttl=30 * 86400):
                if h.get("global", True):
                    out[h["date"]] = h.get("name") or h.get("localName")
        except Exception:
            pass        # unsupported country or API down: holidays just aren't flagged
    return out


def status_on(activity: dict, day: str, hol: dict[str, str]) -> dict:
    if activity.get("closed_notice"):
        return {"status": "closed", "why": "listing says temporarily/permanently closed"}
    p = parse(activity.get("hours", ""))
    if day in hol:
        if p["holiday_closed"]:
            return {"status": "closed", "why": f"closed on public holidays ({hol[day]})"}
    w = p["week"][date.fromisoformat(day).weekday()]
    if w == "closed":
        return {"status": "closed", "why": f"closed on {date.fromisoformat(day):%A}s per listed hours"}
    if day in hol:
        return {"status": "check", "why": f"public holiday: {hol[day]}; hours may differ"}
    if w == "open":
        return {"status": "open", "why": "within listed opening days"}
    return {"status": "unknown", "why": "no opening hours listed" if not activity.get("hours") else "hours text not understood"}
