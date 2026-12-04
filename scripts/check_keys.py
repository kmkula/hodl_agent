"""Check PARLEY_API_KEY and SERPAPI_KEY without printing them. Uses no SerpAPI search credits.

Run from the allin folder, in the same terminal where you exported the keys:
  .venv/bin/python scripts/check_keys.py
"""
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import llm  # noqa: E402


def show(name):
    v = os.environ.get(name, "")
    if not v:
        print(f"{name}: NOT SET in this terminal")
        return None
    issues = []
    if v != v.strip():
        issues.append("has leading/trailing spaces")
    if v[:1] in "\"'" or v[-1:] in "\"'":
        issues.append("contains quote characters")
    print(f"{name}: set, {len(v)} chars, starts '{v[:3]}…'" + (f"  WARNING: {', '.join(issues)}" if issues else ""))
    return v


print("--- Parley")
if show("PARLEY_API_KEY") or os.environ.get("OPENAI_API_KEY"):
    try:
        c = llm.make_client()
        r = c.responses.create(model=llm.AGENT_MODEL, input="Reply with the word ok.", max_output_tokens=50,
                               store=False, **llm.reasoning(llm.AGENT_EFFORT))
        print(f"OK: model {llm.AGENT_MODEL} answered: {(r.output_text or '').strip()[:40]!r}")
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {str(e)[:300]}")
        if "model" in str(e).lower():
            print("  -> the key works but this model name may not be available on Parley; try ALLIN_MODEL=<a model Parley lists>")

print("--- SerpAPI")
k = show("SERPAPI_KEY")
if k:
    try:
        r = requests.get("https://serpapi.com/account.json", params={"api_key": k.strip()}, timeout=20)
        j = r.json()
        if r.ok and "error" not in j:
            print(f"OK: plan {j.get('plan_name')}, searches left this month: {j.get('total_searches_left', j.get('plan_searches_left'))}")
        else:
            print(f"FAILED (HTTP {r.status_code}): {j.get('error', r.text[:200])}")
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {str(e)[:200]}")
