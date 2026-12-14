"""Step 3: ask a question. Retrieves the most relevant chunks and asks Gemini to answer only from them, with citations.

Run:  python -m buildregs.ask "What is the minimum width of an escape stair?"
"""
import sys

from google.genai import types

from . import config
from .store import collection

SYSTEM_PROMPT = """You answer questions about the UK Building Regulations Approved Documents (England).
Rules:
- Use ONLY the numbered sources provided. Do not use outside knowledge.
- Cite every claim with its source number, like [1] or [2][3].
- If the sources do not contain the answer, say: "I can't find this in the documents I have." Do not guess.
- Keep answers short and practical. Quote exact figures (widths, heights, values) when the sources give them.
- This is guidance, not legal advice."""


def retrieve(question: str, k: int = config.TOP_K, embed_fn=None) -> list[dict]:
    from .embed import embed
    embed_fn = embed_fn or (lambda q: embed([q], "RETRIEVAL_QUERY")[0])
    res = collection().query(query_embeddings=[embed_fn(question)], n_results=k)
    return [
        {"text": doc, "doc": meta["doc"], "page": meta["page"], "score": round(1 - dist, 3)}
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]


def build_prompt(question: str, sources: list[dict]) -> str:
    blocks = [f"[{i}] ({s['doc']}, page {s['page']})\n{s['text']}" for i, s in enumerate(sources, start=1)]
    return "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


REFUSAL = "can't find this in the documents"


def answer(question: str, sources: list[dict] | None = None) -> dict:
    from .embed import client
    if sources is None:
        sources = retrieve(question)
    resp = client().models.generate_content(
        model=config.CHAT_MODEL,
        contents=build_prompt(question, sources),
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.1),
    )
    return {"answer": resp.text, "sources": sources}


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python -m buildregs.ask "your question"')
    result = answer(" ".join(sys.argv[1:]))
    print("\n" + result["answer"] + "\n\nSources:")
    for i, s in enumerate(result["sources"], start=1):
        print(f"  [{i}] {s['doc']}, page {s['page']} (similarity {s['score']})")


if __name__ == "__main__":
    main()
