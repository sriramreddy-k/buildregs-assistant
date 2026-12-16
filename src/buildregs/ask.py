"""Step 3: ask a question. Retrieves the most relevant chunks and asks Gemini to answer only from them, with citations.

Run:  python -m buildregs.ask "What is the minimum width of an escape stair?"
"""
import sys

from . import config
from .store import collection

SYSTEM_PROMPT = """You answer questions about the UK Building Regulations Approved Documents (England).
Rules:
- Use ONLY the numbered sources provided. Do not use outside knowledge.
- Cite every claim with its source number, like [1] or [2][3].
- If the sources do not contain the answer, say: "I can't find this in the documents I have." Do not guess.
- Keep answers short and practical. Quote exact figures (widths, heights, values) when the sources give them.
- This is guidance, not legal advice."""


def vector_search(question: str, k: int, embed_fn=None) -> list[dict]:
    from .embed import embed
    embed_fn = embed_fn or (lambda q: embed([q], "RETRIEVAL_QUERY")[0])
    res = collection().query(query_embeddings=[embed_fn(question)], n_results=k)
    return [
        {"id": i, "text": doc, "doc": meta["doc"], "page": meta["page"], "score": round(1 - dist, 3)}
        for i, doc, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]


def fuse(result_lists: list[list[dict]], k: int, c: int = 60, weights: list[float] | None = None) -> list[dict]:
    """Reciprocal Rank Fusion: a chunk ranked high by either search method rises to the top.
    Each list gives a chunk weight / (c + rank) points; points are added up across lists."""
    weights = weights or [1.0] * len(result_lists)
    points, chunks = {}, {}
    for w, results in zip(weights, result_lists):
        for rank, r in enumerate(results, start=1):
            points[r["id"]] = points.get(r["id"], 0) + w / (c + rank)
            chunks.setdefault(r["id"], r)
    best = sorted(points, key=points.get, reverse=True)[:k]
    return [dict(chunks[i], score=round(points[i], 4)) for i in best]


def retrieve(question: str, k: int = config.TOP_K, embed_fn=None, mode: str | None = None) -> list[dict]:
    mode = mode or config.RETRIEVAL
    if mode == "vector":
        return vector_search(question, k, embed_fn)
    from .keyword import index
    vec = vector_search(question, config.CANDIDATES, embed_fn)
    kw = index().search(question, config.CANDIDATES)
    return fuse([vec, kw], k, weights=[config.VECTOR_WEIGHT, 1.0])


def build_prompt(question: str, sources: list[dict]) -> str:
    blocks = [f"[{i}] ({s['doc']}, page {s['page']})\n{s['text']}" for i, s in enumerate(sources, start=1)]
    return "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


REFUSAL = "can't find this in the documents"


def answer(question: str, sources: list[dict] | None = None) -> dict:
    from .llm import generate
    if sources is None:
        sources = retrieve(question)
    text = generate(build_prompt(question, sources), system=SYSTEM_PROMPT, temperature=0.1)
    return {"answer": text, "sources": sources}


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python -m buildregs.ask "your question"')
    result = answer(" ".join(sys.argv[1:]))
    print("\n" + result["answer"] + "\n\nSources:")
    for i, s in enumerate(result["sources"], start=1):
        print(f"  [{i}] {s['doc']}, page {s['page']} (score {s['score']})")


if __name__ == "__main__":
    main()
