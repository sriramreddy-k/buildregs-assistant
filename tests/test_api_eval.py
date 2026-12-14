"""API and evaluation tests, no API key needed (Gemini calls are replaced with fakes)."""
from fastapi.testclient import TestClient

from buildregs import api, ask, evaluate


def test_health():
    assert TestClient(api.app).get("/health").json() == {"status": "ok"}


def test_ask_endpoint(monkeypatch):
    fake = {"answer": "1000mm [1]", "sources": [{"doc": "ADB", "page": 3, "score": 0.9, "text": "..."}]}
    monkeypatch.setattr(ask, "answer", lambda q: fake)
    r = TestClient(api.app).post("/ask", json={"question": "Minimum escape stair width?"})
    assert r.status_code == 200 and r.json()["sources"][0]["page"] == 3


def test_ask_rejects_empty_question():
    assert TestClient(api.app).post("/ask", json={"question": ""}).status_code == 422


def test_page_hit_allows_one_page_either_side():
    sources = [{"doc": "ADB", "page": 10}]
    assert evaluate.page_hit(sources, "ADB", "11")
    assert not evaluate.page_hit(sources, "ADB", "13")
    assert not evaluate.page_hit(sources, "ADM", "10")


def test_score():
    rows = [
        {"expected_doc": "ADB", "retrieval_hit": True, "judged_correct": True, "refused": False},
        {"expected_doc": "ADB", "retrieval_hit": False, "judged_correct": False, "refused": False},
        {"expected_doc": "", "retrieval_hit": False, "judged_correct": False, "refused": True},
    ]
    s = evaluate.score(rows)
    assert s["retrieval_hit_rate_%"] == 50.0 and s["answer_accuracy_%"] == 50.0 and s["refusal_accuracy_%"] == 100.0
