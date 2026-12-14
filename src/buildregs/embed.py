"""Turns text into vectors (lists of numbers that capture meaning).

Two options, chosen with EMBED_PROVIDER in .env:
  local  - all-MiniLM-L6-v2 running on your laptop. Free, no limits, works offline. (default)
  gemini - Gemini embedding API. Free tier: about 100 a minute and 1,000 a day, so we pace ourselves.
"""
import re
import time

from google import genai
from google.genai import types

from . import config

_client = None
_window = []  # timestamps of recent embeddings, for pacing

PER_MINUTE = int(getattr(config, "EMBED_PER_MINUTE", 90))  # stay a little under the 100/min limit


def client() -> genai.Client:
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise SystemExit("GEMINI_API_KEY is missing. Copy .env.example to .env and add your key.")
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def _wait_for_room(n: int) -> None:
    """Sleep until sending n more embeddings keeps us under PER_MINUTE in the last 60 seconds."""
    while True:
        now = time.time()
        while _window and now - _window[0] > 60:
            _window.pop(0)
        if len(_window) + n <= PER_MINUTE:
            _window.extend([now] * n)
            return
        time.sleep(60 - (now - _window[0]) + 0.5)


_local_fn = None


def _embed_local(texts: list[str]) -> list[list[float]]:
    global _local_fn
    if _local_fn is None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        _local_fn = DefaultEmbeddingFunction()   # downloads an 80 MB model the first time
    return [list(map(float, v)) for v in _local_fn(texts)]


def embed(texts: list[str], task_type: str, batch_size: int = 30) -> list[list[float]]:
    """task_type is RETRIEVAL_DOCUMENT for chunks and RETRIEVAL_QUERY for questions (used by Gemini only)."""
    if config.EMBED_PROVIDER == "local":
        return _embed_local(texts)
    vectors = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        for attempt in range(6):
            _wait_for_room(len(batch))
            try:
                resp = client().models.embed_content(
                    model=config.EMBED_MODEL,
                    contents=batch,
                    config=types.EmbedContentConfig(task_type=task_type),
                )
                vectors.extend(e.values for e in resp.embeddings)
                break
            except Exception as err:
                msg = str(err)
                if "401" in msg or "403" in msg:  # wrong key: retrying won't help
                    raise SystemExit(f"Authentication failed. Check GEMINI_API_KEY in .env.\n{msg[:200]}")
                if "per day" in msg:
                    raise SystemExit("Daily Gemini embedding quota used up. Run again tomorrow (progress is saved), "
                                     "or set EMBED_PROVIDER=local in .env.")
                if "429" not in msg and attempt >= 2:
                    raise
                hint = re.search(r"retry in ([\d.]+)s", msg)
                wait = float(hint.group(1)) + 1 if hint else 15 * (attempt + 1)
                print(f"  Rate limit reached, waiting {wait:.0f}s...")
                time.sleep(wait)
        else:
            raise RuntimeError("Embedding failed after 6 attempts")
    return vectors
