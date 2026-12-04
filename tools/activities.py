"""Activities from Wikivoyage listing templates ({{see}}, {{do}}, {{eat}}, {{listing|type=...}}),
with coordinates from the listing or Wikidata (P625).

Listing descriptions are free text written by strangers: they are returned to the model only inside
<untrusted_listing> tags and are never used to take actions or create links."""
import re
import unicodedata

import net
from tools import airports, budget, geo, links

API = "https://en.wikivoyage.org/w/api.php"
WD_API = "https://www.wikidata.org/w/api.php"
KINDS = {"see", "do", "eat", "drink"}
MAX_DISTRICTS = 8
CLOSED_RE = re.compile(r"(temporar(il)?y closed|permanently closed|closed (for|until|due)|under renovation|"
                       r"closed indefinitely|no longer (open|operat))", re.I)


# ---------------------------------------------------------------- wikitext parsing
def _templates(text: str):
    """Yield the inner text of every top-level {{...}} (brace-matched, so nested templates are fine)."""
    i, n = 0, len(text)
    while True:
        i = text.find("{{", i)
        if i < 0:
            return
        depth, j = 0, i
        while j < n - 1:
            if text.startswith("{{", j):
                depth += 1
                j += 2
            elif text.startswith("}}", j):
                depth -= 1
                j += 2
                if depth == 0:
                    yield text[i + 2:j - 2]
                    break
            else:
                j += 1
        else:
            return
        i = j


def _split_params(body: str) -> list[str]:
    parts, depth, cur, k = [], 0, [], 0
    while k < len(body):
        two = body[k:k + 2]
        if two in ("{{", "[["):
            depth += 1
            cur.append(two)
            k += 2
            continue
        if two in ("}}", "]]"):
            depth = max(0, depth - 1)
            cur.append(two)
            k += 2
            continue
        if body[k] == "|" and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(body[k])
        k += 1
    parts.append("".join(cur))
    return parts


def clean(s: str) -> str:
    s = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>|<!--.*?-->", "", s or "", flags=re.S)
    # currency templates: {{EUR|15}} / {{€|15|...}} -> "EUR 15"
    # (ISO codes go after the number, "15 EUR", which the fee parser reads as an explicit currency)
    s = re.sub(r"\{\{\s*([A-Z]{3})\s*\|\s*([\d.,]+)[^{}]*\}\}", r"\2 \1", s)
    s = re.sub(r"\{\{\s*(€|£|\$|¥)\s*\|\s*([\d.,]+)[^{}]*\}\}", r"\1\2", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", "", s)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    return " ".join(s.split())


def parse_listings(wikitext: str, page: str) -> list[dict]:
    out = []
    for body in _templates(wikitext):
        parts = _split_params(body)
        head = parts[0].strip().lower()
        fields = {}
        for p in parts[1:]:
            if "=" in p:
                k, v = p.split("=", 1)
                fields[k.strip().lower()] = v.strip()
        kind = fields.get("type", "").lower() if head == "listing" else head
        if kind not in KINDS or not fields.get("name"):
            continue
        out.append({"kind": kind, "name": clean(fields["name"])[:90], "alt": clean(fields.get("alt", ""))[:90],
                    "lat": _f(fields.get("lat")), "lon": _f(fields.get("long")),
                    "hours": clean(fields.get("hours", ""))[:160], "price": clean(fields.get("price", ""))[:120],
                    "url": fields.get("url", "").strip(), "wikidata": fields.get("wikidata", "").strip(),
                    "address": clean(fields.get("address", ""))[:100],
                    "content": clean(fields.get("content", ""))[:400], "page": page})
    return out


def _f(v):
    try:
        x = float(str(v).strip())
        return x if x == x else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- fetching
def _page(title: str) -> tuple[str, str] | None:
    r = net.get_json(API, {"action": "parse", "page": title, "prop": "wikitext", "format": "json",
                           "redirects": 1, "formatversion": 2}, ttl=7 * 86400)
    if "parse" not in r:
        return None
    return r["parse"]["title"], r["parse"]["wikitext"]


def _search_title(q: str) -> str | None:
    r = net.get_json(API, {"action": "query", "list": "search", "srsearch": q, "srlimit": 1, "format": "json",
                           "formatversion": 2}, ttl=7 * 86400)
    hits = r.get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def _pages(titles: list[str]) -> list[tuple[str, str]]:
    if not titles:
        return []
    r = net.get_json(API, {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                           "format": "json", "formatversion": 2, "titles": "|".join(titles)}, ttl=7 * 86400)
    out = []
    for p in r.get("query", {}).get("pages", []):
        if p.get("revisions"):
            out.append((p["title"], p["revisions"][0]["slots"]["main"]["content"]))
    return out


def _wikidata_coords(qids: list[str]) -> dict[str, tuple[float, float]]:
    out = {}
    qids = [q for q in dict.fromkeys(qids) if re.fullmatch(r"Q\d+", q)]
    for i in range(0, len(qids), 50):
        r = net.get_json(WD_API, {"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "claims",
                                  "format": "json"}, ttl=30 * 86400)
        for q, e in (r.get("entities") or {}).items():
            try:
                v = e["claims"]["P625"][0]["mainsnak"]["datavalue"]["value"]
                out[q] = (float(v["latitude"]), float(v["longitude"]))
            except (KeyError, IndexError, TypeError):
                pass
    return out


NEAR_KM = 150            # a city's guide must be centred within this distance of its airport
DISAMBIG_RE = re.compile(r"\{\{\s*(disamb|dab|disambiguation)", re.I)
GEO_RE = re.compile(r"\{\{geo\s*\|\s*([-\d.]+)\s*\|\s*([-\d.]+)", re.I)
_COUNTRY_NAME = {}
for _n, _c in sorted(airports.COUNTRIES.items(), key=lambda kv: len(kv[0])):
    _COUNTRY_NAME[_c] = _n                     # longest name wins: "CO" -> "colombia", "US" -> "united states"


class NoGuide(ValueError):
    pass


def _geo(text: str):
    m = GEO_RE.search(text)
    return (float(m.group(1)), float(m.group(2))) if m else None


def _search_titles(q: str, n: int = 6) -> list[str]:
    r = net.get_json(API, {"action": "query", "list": "search", "srsearch": q, "srlimit": n, "format": "json",
                           "formatversion": 2}, ttl=7 * 86400)
    return [h["title"] for h in r.get("query", {}).get("search", [])]


def _closest(titles: list[str], near: tuple[float, float], country: str, city: str = "") -> tuple[str, str] | None:
    """Of several candidate guides (e.g. the entries of a disambiguation page), the one whose {{geo}} is
    nearest the destination airport, within NEAR_KM. One batched API call."""
    titles = [t for t in dict.fromkeys(titles) if t and ":" not in t][:50]
    if not titles:
        return None
    r = net.get_json(API, {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                           "redirects": 1, "format": "json", "formatversion": 2, "titles": "|".join(titles)},
                     ttl=7 * 86400)
    best, by_name = None, None
    cname = _COUNTRY_NAME.get(country, "")
    want = _fold(city)
    for p in r.get("query", {}).get("pages", []):
        if not p.get("revisions"):
            continue
        text = p["revisions"][0]["slots"]["main"]["content"]
        if DISAMBIG_RE.search(text):
            continue
        # a disambiguation page also links regions and countries ("Central Valley (Costa Rica)", "Costa Rica");
        # rank pages named after the city itself first, then by distance
        named = _fold(p["title"].split(" (")[0]) == want
        g = _geo(text)
        if g is not None:
            d = geo.km(g, near)
            key = (d > 50, not named, d)    # a nearby guide beats a same-named one far away (state vs city)
            if d <= NEAR_KM and (best is None or key < best[0]):
                best = (key, p["title"], text)
        elif named and cname and cname in p["title"].lower() and by_name is None:
            by_name = (p["title"], text)        # no coordinates, but the title names the right country
    return best[1:] if best else by_name


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def guide_page(city: str, country: str, near: tuple[float, float]) -> tuple[str, str]:
    """Find the Wikivoyage guide for the destination airport's city.
    Handles disambiguation pages ("Cartagena" -> Colombia or Spain, "San Jose" -> Costa Rica or California)
    and wrong-city matches by picking the candidate closest to the airport."""
    got, exact = _page(city), True
    if not got:
        alt = _search_title(city)
        got, exact = (_page(alt) if alt else None), False
    if got:
        title, text = got
        g = _geo(text)
        # an exact-title page without coordinates is trusted; a search hit must prove it's near the airport
        if not DISAMBIG_RE.search(text) and (geo.km(g, near) <= NEAR_KM if g else exact):
            return got
    cands = []
    if got and DISAMBIG_RE.search(got[1]):
        cands += [t.strip() for t in re.findall(r"\[\[([^\]|#]+)", got[1])]
    pick = _closest(cands, near, country, city) if cands else None
    if not pick:
        cname = _COUNTRY_NAME.get(country, country)
        pick = _closest(_search_titles(f"{city} {cname}"), near, country, city)
    if not pick:
        raise NoGuide(f"no Wikivoyage travel guide found for {city} ({country}). Tell the traveler plainly; "
                      "suggest the nearest larger city or its airport code. Don't keep calling tools.")
    return pick


def find(city: str, country: str, fallback_center: tuple[float, float], reg: links.Registry) -> dict:
    title, text = guide_page(city, country, fallback_center)
    m = GEO_RE.search(text)
    center = (float(m.group(1)), float(m.group(2))) if m else fallback_center
    districts = list(dict.fromkeys(d.split("#")[0] for d in re.findall(r"\[\[(" + re.escape(title) + r"/[^\]|#]+)", text)))
    if len(districts) < 2 and sum(l["kind"] in ("see", "do") and l["lat"] is not None
                                  for l in parse_listings(text, title)) < 5:
        # huge cities keep their sights on borough district pages ("New York City" -> "Manhattan/Midtown"):
        # follow the guide's links to other subpages, in the order the guide lists them
        districts += [d for d in dict.fromkeys(x.split("#")[0].strip() for x in re.findall(r"\[\[([^\]|#:]+/[^\]|#]+)", text))
                      if d not in districts]
    pages = [(title, text)] + _pages(districts[:MAX_DISTRICTS])
    items, seen = [], set()
    for ptitle, ptext in pages:
        for l in parse_listings(ptext, ptitle):
            k = l["wikidata"] or l["name"].lower()
            if k not in seen:
                seen.add(k)
                items.append(l)
    need = [l["wikidata"] for l in items if l["lat"] is None and l["wikidata"]]
    coords = _wikidata_coords(need) if need else {}
    kept = []
    for l in items:
        if l["lat"] is None and l["wikidata"] in coords:
            l["lat"], l["lon"] = coords[l["wikidata"]]
        if l["lat"] is None or l["lon"] is None:
            continue
        if geo.km(center, (l["lat"], l["lon"])) > 60:      # stray coordinates or day trips far away
            continue
        kept.append(l)
    acts, eats = [], []
    for l in kept:
        fee = budget.parse_fee(l["price"], country) if l["kind"] in ("see", "do") else {"usd": None, "basis": ""}
        rec = {**l, "fee_usd": fee["usd"], "fee_basis": fee["basis"],
               "closed_notice": bool(CLOSED_RE.search(l["hours"] + " " + l["content"])),
               "district": l["page"].split("/", 1)[1] if "/" in l["page"] else "",
               "km_from_center": round(geo.km(center, (l["lat"], l["lon"])), 1)}
        rec["map_link_id"] = reg.add(links.osm_point(l["lat"], l["lon"]), f"{l['name'][:50]} on the map")
        rec["info_link_id"] = (reg.add(l["url"], f"{l['name'][:50]} (official site)", official=True)
                               if l["url"] else None) or reg.add(links.wikivoyage(l["page"]), f"Wikivoyage: {l['page']}")
        if l["kind"] in ("see", "do"):
            acts.append(rec)
        elif l["kind"] == "eat":          # "drink" listings are bars/clubs: not dinner spots
            eats.append(rec)
    # notable first: has Wikidata item, has hours, longer description
    acts.sort(key=lambda a: (not a["wikidata"], not a["hours"], -len(a["content"])))
    for i, a in enumerate(acts):
        a["id"] = f"A{i + 1}"
    for i, e in enumerate(eats):
        e["id"] = f"E{i + 1}"
    return {"title": title, "center": center, "activities": acts, "eats": eats,
            "guide_link_id": reg.add(links.wikivoyage(title), f"Wikivoyage guide: {title}"),
            "stats": {"pages": len(pages), "listings": len(items), "with_coords": len(kept),
                      "dropped_no_coords": len(items) - len(kept)}}
