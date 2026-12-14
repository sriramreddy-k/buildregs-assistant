"""Step 2: embed the chunks and save them in a local Chroma vector database.

Run:          python -m buildregs.store
Start fresh:  python -m buildregs.store --reset

It RESUMES by default: chunks already in the database are skipped,
so if it stops halfway (rate limit, closed laptop), just run it again.
"""
import json
import sys
import time

import chromadb

from . import config


def collection(reset: bool = False):
    db = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
    if reset:
        try:
            db.delete_collection(config.COLLECTION)
        except Exception:
            pass
    return db.get_or_create_collection(config.COLLECTION, metadata={"hnsw:space": "cosine"})


def load_chunks() -> list[dict]:
    if not config.CHUNKS_FILE.exists():
        raise SystemExit("chunks.jsonl not found. Run `python -m buildregs.ingest` first.")
    with config.CHUNKS_FILE.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def build_index(embed_fn=None, reset: bool = False) -> int:
    from .embed import embed
    embed_fn = embed_fn or (lambda texts: embed(texts, "RETRIEVAL_DOCUMENT"))
    chunks = load_chunks()
    col = collection(reset=reset)

    done = set(col.get(include=[])["ids"]) if col.count() else set()
    todo = [c for c in chunks if c["id"] not in done]
    print(f"{len(done)} chunks already stored, {len(todo)} to embed")
    print(f"Embedding with: {config.EMBED_PROVIDER}")
    if todo and config.EMBED_PROVIDER == "gemini":
        minutes = len(todo) / 90
        print(f"Gemini free tier pace is about 90 per minute (max 1,000 a day), so this takes roughly {minutes:.0f} minutes. You can stop and resume any time.")

    step, start = (30 if config.EMBED_PROVIDER == "gemini" else 200), time.time()
    for i in range(0, len(todo), step):
        part = todo[i:i + step]
        col.add(
            ids=[c["id"] for c in part],
            documents=[c["text"] for c in part],
            metadatas=[{"doc": c["doc"], "page": c["page"]} for c in part],
            embeddings=embed_fn([c["text"] for c in part]),
        )
        n = min(i + step, len(todo))
        print(f"Indexed {len(done) + n}/{len(chunks)}  ({(time.time() - start) / 60:.1f} min)")
    return col.count()


def main() -> None:
    print(f"Done: {build_index(reset='--reset' in sys.argv)} chunks in the vector store")


if __name__ == "__main__":
    main()
