"""Currency checks for entry fees and the no-prices gate. Run: .venv/bin/python tests/test_currency.py
Uses live exchange rates (one cached call), so amounts are checked against the rate, not hard-coded."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ALLIN_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test.db"))
import db  # noqa: E402

db.init()
from agent import MONEY_RE  # noqa: E402
from tools.budget import parse_fee, usd_rate  # noqa: E402

FAILS = []


def fee(text, country, amount, cur):
    """Expect `text` in `country` to parse as `amount` of `cur` (None = unknown, 0 = free)."""
    got = parse_fee(text, country)
    if amount is None:
        ok = got["usd"] is None
        want = "unknown"
    elif amount == 0:
        ok = got["usd"] == 0
        want = "free"
    else:
        exp = round(amount * usd_rate(cur), 2)
        ok = got["usd"] is not None and abs(got["usd"] - exp) <= 0.011
        want = f"{amount:g} {cur} = ${exp}"
    print(f"{'ok  ' if ok else 'FAIL'} {country}  {text!r:42} -> {got['basis']:24} ${got['usd']}   (want {want})")
    if not ok:
        FAILS.append(text)


# 1. "$" is the local currency where locals write it so
fee("$50", "MX", 50, "MXN")
fee("Admission $20.000", "CO", 20000, "COP")
fee("$3.500 adults", "CL", 3500, "CLP")
fee("$1,500", "AR", 1500, "ARS")
fee("$25", "US", 25, "USD")
fee("$12", "FR", 12, "USD")                 # "$" in a euro country: dollars, not euros
fee("US$15", "MX", 15, "USD")
fee("R$40", "BR", 40, "BRL")
fee("M$59, free for children under 12", "MX", 59, "MXN")
fee("COP$30,000 (foreigner)", "CO", 30000, "COP")
fee("$U 300", "UY", 300, "UYU")
fee("¥1,500", "JP", 1500, "JPY")
fee("¥60", "CN", 60, "CNY")
fee("100 kr", "SE", 100, "SEK")
fee("100 kr", "NO", 100, "NOK")
fee("1,500 kr", "IS", 1500, "ISK")
fee("100 kr", "FR", None, None)             # "kr" outside the Nordics: unknown, not guessed
# 2. currencies the old ECB-only source couldn't convert
fee("50.000 VND", "VN", 50000, "VND")
fee("70 dirhams", "MA", 70, "MAD")
fee("S/ 15", "PE", 15, "PEN")
fee("EGP 450", "EG", 450, "EGP")
fee("AED 50", "AE", 50, "AED")
fee("JOD 50", "JO", 50, "JOD")
fee("₫150,000", "VN", 150000, "VND")
# 3. thousands separators
fee("1.500 Ft", "HU", 1500, "HUF")
fee("Rp 25.000", "ID", 25000, "IDR")
fee("1 500 Ft", "HU", 1500, "HUF")
fee("CHF 12.50", "CH", 12.5, "CHF")
fee("€7,50", "PT", 7.5, "EUR")
fee("€1.50", "PT", 1.5, "EUR")
fee("2,000 yen", "JP", 2000, "JPY")
# a bare number is in the destination's currency
fee("Entry 500", "TH", 500, "THB")
fee("30000", "VN", 30000, "VND")
# earlier fixes still hold
fee("EUR 15", "PT", 15, "EUR")
fee("Free on Sundays, otherwise €6", "PT", 6, "EUR")
fee("Free", "PT", 0, None)
fee("€10, seniors 65+ €5", "ES", 10, "EUR")
fee("Open 10:00-18:00", "PT", None, None)
fee("ages 13-25: €8", "IT", 8, "EUR")
fee("€2,000,000", "FR", None, None)         # implausible as an entry fee: unknown, not $2M

# 6. the no-prices gate catches non-dollar money
for text, money in [("entry is 500 baht", True), ("about 2,000 yen", True), ("Rp 25.000 at the gate", True),
                    ("tickets cost 1.500 Ft", True), ("R$ 40 at the door", True), ("₫50,000 for a coffee", True),
                    ("costs 15 soles", True), ("pay 300 pesos", True), ("€12 each", True), ("50 AED", True),
                    ("Rs 200 entry", True), ("a 300 ft climb to the top", False), ("Day 2 has 3 stops", False),
                    ("leave by 10:30 for the 12 km walk", False), ("rated 4.5 by 2,000 visitors", False)]:
    hit = bool(MONEY_RE.search(text))
    ok = hit == money
    print(f"{'ok  ' if ok else 'FAIL'} MONEY_RE {text!r:40} -> {'blocked' if hit else 'allowed'}")
    if not ok:
        FAILS.append(text)

print(f"\n{'ALL PASS' if not FAILS else f'{len(FAILS)} FAILED'}")
sys.exit(1 if FAILS else 0)
