"""Airport lookup from the bundled OurAirports extract (public domain): large and medium airports
with scheduled service and an IATA code."""
import csv
import difflib
import os
import unicodedata

PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "airports.csv")

# cities with several big airports: the one most international flights use
PRIMARY = {"new york": "JFK", "london": "LHR", "paris": "CDG", "tokyo": "HND", "washington": "IAD",
           "rome": "FCO", "milan": "MXP", "chicago": "ORD", "moscow": "SVO", "sao paulo": "GRU",
           "buenos aires": "EZE", "istanbul": "IST", "seoul": "ICN", "osaka": "KIX", "bangkok": "BKK",
           "shanghai": "PVG", "beijing": "PEK", "houston": "IAH", "dallas": "DFW", "toronto": "YYZ",
           "montreal": "YUL", "berlin": "BER", "stockholm": "ARN", "oslo": "OSL", "jakarta": "CGK",
           "rio de janeiro": "GIG", "mexico city": "MEX", "dubai": "DXB", "los angeles": "LAX",
           "san francisco": "SFO", "miami": "MIA", "orlando": "MCO", "venice": "VCE", "bali": "DPS",
           "cancun": "CUN", "reykjavik": "KEF", "marrakech": "RAK", "cape town": "CPT", "sydney": "SYD",
           "melbourne": "MEL", "honolulu": "HNL", "vancouver": "YVR"}


# OurAirports "municipality" is often a suburb or the local-language name: the city travelers mean
CITY_FIX = {"CDG": "Paris", "ORY": "Paris", "ATH": "Athens", "VCE": "Venice", "MXP": "Milan", "LIN": "Milan",
            "BGY": "Milan", "NAP": "Naples", "TPE": "Taipei", "EDI": "Edinburgh", "DPS": "Bali", "NRT": "Tokyo",
            "FLR": "Florence", "KRK": "Krakow", "BRU": "Brussels", "KUL": "Kuala Lumpur", "GOA": "Genoa",
            "PTY": "Panama City", "LJU": "Ljubljana", "OTP": "Bucharest", "BGO": "Bergen", "TRD": "Trondheim",
            "LYS": "Lyon", "MRS": "Marseille", "CEB": "Cebu City", "AUA": "Aruba", "CFU": "Corfu", "FRA": "Frankfurt",
            "JTR": "Santorini", "IBZ": "Ibiza", "NCE": "Nice", "HNL": "Honolulu", "OGG": "Maui", "MAN": "Manchester",
            "BHX": "Birmingham", "PEK": "Beijing", "PKX": "Beijing", "MNL": "Manila", "HEL": "Helsinki", "OSL": "Oslo",
            "PVG": "Shanghai", "SHA": "Shanghai", "SYD": "Sydney", "HAN": "Hanoi", "EZE": "Buenos Aires",
            "SJO": "San Jose", "GIG": "Rio de Janeiro", "KEF": "Reykjavik", "BOG": "Bogota",
            "SXM": "Sint Maarten", "GRU": "Sao Paulo", "CUN": "Cancun", "MDE": "Medellin", "RAK": "Marrakech",
            "BER": "Berlin", "IST": "Istanbul", "ICN": "Seoul", "BKK": "Bangkok", "LGW": "London", "STN": "London",
            # from scripts/audit_guides.py: airports listed under a suburb or island name (2026-12-03)
            "MVD": "Montevideo", "CCS": "Caracas", "ZAG": "Zagreb", "LEJ": "Leipzig", "TIA": "Tirana", "LIL": "Lille",
            "TRS": "Trieste", "MFM": "Macau", "SAW": "Istanbul", "LTN": "London", "RZE": "Rzeszów",
            "KLU": "Klagenfurt", "FEZ": "Fez", "MRU": "Mauritius", "RUN": "Réunion", "ACE": "Lanzarote",
            "ANU": "Antigua", "IPC": "Easter Island", "LPQ": "Luang Prabang", "LIH": "Kauai", "EFL": "Kefalonia",
            "KGS": "Kos", "LPA": "Gran Canaria", "FUE": "Fuerteventura", "MAH": "Menorca", "MZT": "Mazatlán",
            "DJE": "Djerba", "SKP": "Skopje", "ADB": "Izmir", "TRN": "Turin", "VRN": "Verona", "GRZ": "Graz",
            "FMO": "Münster", "OSR": "Ostrava", "PQC": "Phu Quoc", "KOS": "Sihanoukville", "SSH": "Sharm el-Sheikh",
            "BJX": "Guanajuato", "CHQ": "Chania", "SPX": "Cairo", "DWC": "Dubai", "KNO": "Medan", "USM": "Ko Samui",
            "SDJ": "Sendai", "FSZ": "Shizuoka", "EIS": "Tortola", "GOX": "Goa", "OVD": "Oviedo",
            "CAP": "Cap-Haïtien", "SID": "Sal", "BVC": "Boa Vista", "CAY": "Cayenne", "LLW": "Lilongwe",
            "BEN": "Benghazi", "ORN": "Oran", "TZL": "Tuzla", "BNX": "Banja Luka", "ROR": "Palau",
            "MAJ": "Majuro", "PIK": "Ayr", "RMU": "Murcia", "XPL": "Comayagua", "ESM": "Esmeraldas",
            "ZSA": "San Salvador Island", "SNC": "Salinas (Ecuador)", "BLA": "Puerto la Cruz",
            "VLN": "Valencia (Venezuela)", "TAB": "Tobago", "CCK": "Cocos (Keeling) Islands"}
# places without their own airport: (airport, guide city)
ALIAS = {"kyoto": ("KIX", "Kyoto"), "nara": ("KIX", "Nara"), "amalfi coast": ("NAP", "Amalfi Coast"),
         "tulum": ("CUN", "Tulum"), "playa del carmen": ("CUN", "Playa del Carmen"), "siena": ("FLR", "Siena"),
         "sintra": ("LIS", "Sintra"), "cinque terre": ("GOA", "Cinque Terre"), "sedona": ("PHX", "Sedona"),
         "hoi an": ("DAD", "Hoi An"), "bruges": ("BRU", "Bruges"), "kotor": ("TIV", "Kotor"), "jaipur": ("JAI", "Jaipur"),
         # Wikivoyage's "New York" is a disambiguation page (state vs city); the city guide is "New York City"
         "new york": ("JFK", "New York City"), "new york city": ("JFK", "New York City"),
         "nyc": ("JFK", "New York City")}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()
    return " ".join(s.replace("-", " ").split())


_BY_IATA: dict[str, dict] = {}
_BY_CITY: dict[str, list[dict]] = {}
with open(PATH, encoding="utf-8") as f:
    for r in csv.DictReader(f):
        r["lat"], r["lon"] = float(r["lat"]), float(r["lon"])
        # "Dubai(Jebel Ali)" -> Dubai, "Leeds, West Yorkshire" -> Leeds, "Montreal/Dorval" -> Montreal
        r["city"] = CITY_FIX.get(r["iata"]) or r["city"].split("(")[0].split("/")[0].split(",")[0].strip()
        _BY_IATA[r["iata"]] = r
        _BY_CITY.setdefault(_norm(r["city"]), []).append(r)
for _c, _i in list(PRIMARY.items()):
    if _i in _BY_IATA:
        _BY_IATA[_i]["city"] = _BY_IATA[_i]["city"] if _i in CITY_FIX else _c.title()


COUNTRIES = {"united states": "US", "usa": "US", "us": "US", "america": "US", "canada": "CA", "mexico": "MX",
             "costa rica": "CR", "portugal": "PT", "spain": "ES", "france": "FR", "italy": "IT", "germany": "DE",
             "united kingdom": "GB", "uk": "GB", "england": "GB", "scotland": "GB", "ireland": "IE", "greece": "GR",
             "netherlands": "NL", "belgium": "BE", "switzerland": "CH", "austria": "AT", "iceland": "IS",
             "norway": "NO", "sweden": "SE", "denmark": "DK", "finland": "FI", "poland": "PL", "czechia": "CZ",
             "czech republic": "CZ", "hungary": "HU", "croatia": "HR", "turkey": "TR", "morocco": "MA", "egypt": "EG",
             "japan": "JP", "south korea": "KR", "korea": "KR", "china": "CN", "thailand": "TH", "vietnam": "VN",
             "indonesia": "ID", "philippines": "PH", "singapore": "SG", "malaysia": "MY", "india": "IN",
             "australia": "AU", "new zealand": "NZ", "brazil": "BR", "argentina": "AR", "chile": "CL", "peru": "PE",
             "colombia": "CO", "south africa": "ZA", "kenya": "KE", "uae": "AE", "israel": "IL", "jamaica": "JM",
             "dominican republic": "DO", "puerto rico": "PR", "bahamas": "BS", "panama": "PA", "ecuador": "EC"}
US_STATES = {"alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
             "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
             "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
             "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
             "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
             "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
             "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
             "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
             "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
             "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY"}


def _qualifies(r: dict, q: str) -> bool:
    """Does 'Portland, <q>' fit this airport? q = country name/code or US state name/code."""
    if not q:
        return True
    cc = COUNTRIES.get(q, q.upper() if len(q) == 2 else None)
    if cc and r["country"] == cc:
        return True
    st = US_STATES.get(q, q.upper() if len(q) == 2 else None)
    return bool(st and r["country"] == "US" and r["region"] == st)


def by_iata(code: str) -> dict | None:
    return _BY_IATA.get((code or "").strip().upper())


def resolve(text: str) -> dict:
    """City name or IATA code -> {"match": airport | None, "suggestions": [...]}."""
    raw = (text or "").strip()
    if len(raw) == 3 and raw.isalpha() and by_iata(raw):
        return {"match": by_iata(raw), "suggestions": []}
    city = _norm(raw.split(",")[0].split("(")[0])
    qual = _norm(raw.split(",", 1)[1]) if "," in raw else ""
    if city in ALIAS and by_iata(ALIAS[city][0]) and _qualifies(by_iata(ALIAS[city][0]), qual):
        return {"match": {**by_iata(ALIAS[city][0]), "city": ALIAS[city][1]}, "suggestions": []}
    if city in PRIMARY and by_iata(PRIMARY[city]) and _qualifies(by_iata(PRIMARY[city]), qual):
        return {"match": by_iata(PRIMARY[city]), "suggestions": []}
    rows = [r for r in _BY_CITY.get(city, []) if _qualifies(r, qual)]
    if rows:
        rows = sorted(rows, key=lambda r: r["type"] != "large_airport")
        return {"match": rows[0], "suggestions": [r["iata"] for r in rows[1:4]]}
    close = difflib.get_close_matches(city, list(_BY_CITY), n=3, cutoff=0.8)
    return {"match": None, "suggestions": [f"{c.title()} ({_BY_CITY[c][0]['iata']})" for c in close]}


def public(a: dict) -> dict:
    return {k: a[k] for k in ("iata", "name", "city", "country", "region", "lat", "lon")}
