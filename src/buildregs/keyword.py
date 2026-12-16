"""Keyword search (BM25) over the chunks, to sit beside meaning-based (vector) search.

Why: vector search is good at meaning ("how wide must stairs be" ~ "minimum stair width"),
but weak at exact technical terms and numbers ("air permeability", "U-value", "1:12").
BM25 is the classic search-engine formula that rewards chunks containing the rare words of
the question. Using both ("hybrid search") usually finds more of the right pages.
"""
import json
import math
import re
from collections import Counter

from . import config

TOKEN = re.compile(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)*")
STOPWORDS = set("""a an the of to in on for and or is are be by with as at from that this what which when where
how should must does do can it its into than then there their any each per not no""".split())

_index = None
_index_key = None


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


class BM25:
    def __init__(self, chunks: list[dict], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.docs = [Counter(tokenize(c["text"])) for c in chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lengths) / max(len(self.lengths), 1)
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def search(self, query: str, k: int) -> list[dict]:
        terms = [t for t in tokenize(query) if t in self.idf]
        scores = []
        for i, (d, length) in enumerate(zip(self.docs, self.lengths)):
            s = 0.0
            for t in terms:
                f = d.get(t, 0)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * length / self.avg))
            if s > 0:
                scores.append((s, i))
        scores.sort(reverse=True)
        return [dict(self.chunks[i], score=round(s, 3)) for s, i in scores[:k]]


def index() -> BM25:
    """Built once and reused; rebuilt automatically if chunks.jsonl changes (e.g. after re-running ingest)."""
    global _index, _index_key
    if not config.CHUNKS_FILE.exists():
        raise SystemExit("chunks.jsonl not found. Run `python -m buildregs.ingest` first.")
    key = (str(config.CHUNKS_FILE), config.CHUNKS_FILE.stat().st_mtime_ns)
    if _index is None or key != _index_key:
        with config.CHUNKS_FILE.open(encoding="utf-8") as f:
            _index = BM25([json.loads(line) for line in f])
        _index_key = key
    return _index
