"""Tests that run without an API key: chunking, and the vector store with a fake embedder."""
import hashlib

import pytest

from buildregs import config, ingest, store, ask


def test_split_respects_size_and_overlap():
    text = ("This is a sentence about stairs. " * 100).strip()
    chunks = ingest.split_text(text, size=200, overlap=50)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    assert chunks[0][-20:].strip()[-10:] in text  # sanity: chunks come from the text


def test_split_rejects_bad_overlap():
    with pytest.raises(ValueError):
        ingest.split_text("abc", size=10, overlap=10)


def test_short_text_is_one_chunk():
    assert ingest.split_text("Short text.", size=800, overlap=150) == ["Short text."]


def fake_embed(texts):
    """Bag-of-words hashing: similar wording gives similar vectors. Good enough to test retrieval wiring."""
    vecs = []
    for t in texts:
        v = [0.0] * 64
        for w in t.lower().split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        vecs.append(v)
    return vecs


def test_index_and_retrieve(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CHUNKS_FILE", tmp_path / "chunks.jsonl")
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path / "chroma")
    config.CHUNKS_FILE.write_text(
        '{"id": "a", "doc": "ADB", "page": 3, "text": "escape stair minimum width is 1000mm"}\n'
        '{"id": "b", "doc": "ADL", "page": 9, "text": "wall insulation u-value target for new homes"}\n',
        encoding="utf-8",
    )
    assert store.build_index(embed_fn=fake_embed) == 2
    hits = ask.retrieve("minimum width of escape stair", k=1, embed_fn=lambda q: fake_embed([q])[0], mode="hybrid")
    assert hits[0]["doc"] == "ADB" and hits[0]["page"] == 3


def test_prompt_numbers_sources():
    prompt = ask.build_prompt("q?", [{"doc": "ADB", "page": 1, "text": "x"}, {"doc": "ADM", "page": 2, "text": "y"}])
    assert "[1] (ADB, page 1)" in prompt and "[2] (ADM, page 2)" in prompt


def test_fuse_combines_rankings_and_deduplicates_chunks():
    vector = [
        {"id": "a", "doc": "ADB", "page": 1, "text": "vector first"},
        {"id": "b", "doc": "ADB", "page": 2, "text": "shared"},
    ]
    keyword = [
        {"id": "b", "doc": "ADB", "page": 2, "text": "shared"},
        {"id": "c", "doc": "ADM", "page": 3, "text": "keyword second"},
    ]
    combined = ask.fuse([vector, keyword], k=3)
    assert [row["id"] for row in combined] == ["b", "a", "c"]
    assert len({row["id"] for row in combined}) == 3
    assert combined[0]["score"] > combined[1]["score"] > combined[2]["score"]

