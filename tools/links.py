"""Link registry. Tools register URLs and get back an id; the model only ever handles ids.
The final plan resolves ids here, so a URL the model typed (or one injected into scraped text)
can never reach the user. Only http(s) on allow-listed domains, plus official sites that came from a
structured Wikivoyage listing field, are accepted."""
from urllib.parse import quote_plus, urlencode, urlparse

ALLOWED = ("google.com", "wikivoyage.org", "wikipedia.org", "openstreetmap.org", "wikidata.org")


def _domain_ok(url: str, official: bool) -> bool:
    try:
        u = urlparse(url)
    except ValueError:
        return False
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        return False
    host = u.hostname.lower()
    if any(host == d or host.endswith("." + d) for d in ALLOWED):
        return True
    # official site from a listing's url= field (structured data, but editable by anyone): https only;
    # the UI shows its domain next to the link
    return official and u.scheme == "https"


class Registry:
    def __init__(self, data: dict | None = None):
        self.links: dict[str, dict] = dict(data or {})

    def add(self, url: str, label: str, official: bool = False) -> str | None:
        if not url or not _domain_ok(url, official) or len(url) > 600:
            return None
        for lid, l in self.links.items():
            if l["url"] == url:
                return lid
        lid = f"L{len(self.links) + 1}"
        self.links[lid] = {"url": url, "label": label[:80]}
        return lid

    def get(self, lid: str) -> dict | None:
        return self.links.get(lid)


# ---------- deterministic link builders (no scraping needed)
def google_flights(origin: str, dest: str, out: str, ret: str, adults: int) -> str:
    q = f"Flights from {origin} to {dest} on {out} through {ret} for {adults} adult{'s' if adults > 1 else ''}"
    return "https://www.google.com/travel/flights?" + urlencode({"q": q, "curr": "USD"})


def google_hotel(name: str, city: str, check_in: str, check_out: str) -> str:
    return "https://www.google.com/travel/search?" + urlencode({"q": f"{name} {city}", "checkin": check_in,
                                                               "checkout": check_out})


def osm_point(lat: float, lon: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=17/{lat:.5f}/{lon:.5f}"


def google_route(points: list[tuple[float, float]]) -> str:
    """Walking route through the day's stops, in order."""
    path = "/".join(f"{la:.5f},{lo:.5f}" for la, lo in points[:10])
    return f"https://www.google.com/maps/dir/{path}/data=!4m2!4m1!3e2"


def wikivoyage(title: str) -> str:
    return "https://en.wikivoyage.org/wiki/" + quote_plus(title.replace(" ", "_"), safe="/_")
