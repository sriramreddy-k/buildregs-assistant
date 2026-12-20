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
    hits = ask.retrieve("minimum width of escape stair", k=1, embed_fn=lambda q: fake_embed([q])[0])
    assert hits[0]["doc"] == "ADB" and hits[0]["page"] == 3


def test_prompt_numbers_sources():
    prompt = ask.build_prompt("q?", [{"doc": "ADB", "page": 1, "text": "x"}, {"doc": "ADM", "page": 2, "text": "y"}])
    assert "[1] (ADB, page 1)" in prompt and "[2] (ADM, page 2)" in prompt


def test_index_resumes_without_redoing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CHUNKS_FILE", tmp_path / "chunks.jsonl")
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path / "chroma")
    config.CHUNKS_FILE.write_text(
        '{"id": "a", "doc": "ADB", "page": 1, "text": "stairs width"}\n', encoding="utf-8")
    store.build_index(embed_fn=fake_embed)
    calls = []
    config.CHUNKS_FILE.write_text(
        '{"id": "a", "doc": "ADB", "page": 1, "text": "stairs width"}\n'
        '{"id": "b", "doc": "ADL", "page": 2, "text": "insulation"}\n', encoding="utf-8")
    total = store.build_index(embed_fn=lambda t: calls.append(len(t)) or fake_embed(t))
    assert total == 2 and calls == [1]   # only the new chunk was embedded


def test_bm25_finds_exact_terms():
    from buildregs.keyword import BM25
    chunks = [{"id": "a", "doc": "ADL", "page": 1, "text": "The air permeability should not exceed 8 m3/(h.m2) at 50 Pa."},
              {"id": "b", "doc": "ADL", "page": 2, "text": "Walls should be well insulated to keep the home warm."},
              {"id": "c", "doc": "ADM", "page": 3, "text": "Ramps should have a gradient no steeper than 1:12."}]
    bm = BM25(chunks)
    assert bm.search("maximum air permeability for a dwelling", 1)[0]["id"] == "a"
    assert bm.search("ramp gradient 1:12", 1)[0]["id"] == "c"


def test_fusion_rewards_agreement():
    a = [{"id": "x"}, {"id": "y"}, {"id": "z"}]
    b = [{"id": "y"}, {"id": "w"}]
    fused = ask.fuse([a, b], k=3)
    assert fused[0]["id"] == "y"              # ranked by both lists, so it wins


def test_hybrid_retrieve(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CHUNKS_FILE", tmp_path / "chunks.jsonl")
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path / "chroma")
    config.CHUNKS_FILE.write_text(
        '{"id": "a", "doc": "ADB", "page": 3, "text": "escape stair minimum width is 1000mm"}\n'
        '{"id": "b", "doc": "ADL", "page": 9, "text": "air permeability limit for new dwellings"}\n', encoding="utf-8")
    store.build_index(embed_fn=fake_embed)
    hits = ask.retrieve("air permeability", k=1, embed_fn=lambda q: fake_embed([q])[0], mode="hybrid")
    assert hits[0]["doc"] == "ADL"


def test_weighted_fusion():
    vec = [{"id": "v1"}, {"id": "v2"}]
    kw = [{"id": "k1"}, {"id": "k2"}]
    assert ask.fuse([vec, kw], k=1)[0]["id"] in ("v1", "k1")
    assert ask.fuse([vec, kw], k=1, weights=[3.0, 1.0])[0]["id"] == "v1"
    assert ask.fuse([vec, kw], k=1, weights=[1.0, 3.0])[0]["id"] == "k1"
