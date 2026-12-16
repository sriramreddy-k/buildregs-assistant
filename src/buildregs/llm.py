"""One place for every Gemini text call, with pacing and retries.

The free tier only allows a few requests per minute (and a daily cap), so we:
  - wait between calls to stay under GEN_PER_MINUTE,
  - on a 429 "per minute" error, wait the time Google suggests and try again,
  - on a 429 "per day" error, stop with a clear message (no point retrying for hours).
"""
import re
import time

from google.genai import types

from . import config

_recent: list[float] = []


def _pace() -> None:
    """Sleep if needed so we never send more than GEN_PER_MINUTE calls in any 60 seconds."""
    while True:
        now = time.time()
        while _recent and now - _recent[0] > 60:
            _recent.pop(0)
        if len(_recent) < config.GEN_PER_MINUTE:
            _recent.append(now)
            return
        time.sleep(60 - (now - _recent[0]) + 0.5)


def generate(prompt: str, system: str | None = None, temperature: float = 0.1, model: str | None = None) -> str:
    from .embed import client
    cfg = types.GenerateContentConfig(system_instruction=system, temperature=temperature)
    for attempt in range(6):
        _pace()
        try:
            resp = client().models.generate_content(model=model or config.CHAT_MODEL, contents=prompt, config=cfg)
            return resp.text or ""
        except Exception as err:
            msg = str(err)
            if "401" in msg or "403" in msg:
                raise SystemExit(f"Authentication failed. Check GEMINI_API_KEY in .env.\n{msg[:200]}")
            if "429" not in msg:
                raise
            if "per day" in msg.lower() or "PerDay" in msg:
                raise SystemExit("Daily Gemini quota used up. Progress is saved: run the same command again tomorrow.")
            hint = re.search(r"retry in ([\d.]+)s", msg)
            wait = float(hint.group(1)) + 2 if hint else 20 * (attempt + 1)
            print(f"  Rate limit reached, waiting {wait:.0f}s...")
            time.sleep(wait)
    raise RuntimeError("Gemini call failed after 6 attempts")
