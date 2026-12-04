"""Model client: MIT Parley (OpenAI-compatible Responses API), same setup as the course harness.

Uses PARLEY_API_KEY if set (base URL https://parley.api.mit.edu/v1), else OPENAI_API_KEY.
"""
import os

from openai import OpenAI


def _load_dotenv():
    """Read KEY=value lines from allin/.env (gitignored) without overriding real env vars."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.removeprefix("export ").split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


_load_dotenv()

PARLEY_BASE_URL = "https://parley.api.mit.edu/v1"

AGENT_MODEL = os.environ.get("ALLIN_MODEL", "gpt-5.4-mini")
# reasoning effort for the agent loop; set to "" to omit for models without reasoning
AGENT_EFFORT = os.environ.get("ALLIN_EFFORT", "low")


def make_client() -> OpenAI:
    key = os.environ.get("PARLEY_API_KEY", "").strip()
    if key:
        return OpenAI(api_key=key, base_url=os.environ.get("PARLEY_BASE_URL", "").strip() or PARLEY_BASE_URL,
                      timeout=120, max_retries=2)
    return OpenAI(timeout=120, max_retries=2)  # reads OPENAI_API_KEY; raises if missing


def reasoning(effort: str) -> dict:
    return {"reasoning": {"effort": effort}} if effort else {}
