"""API and evaluation tests, no API key needed (Gemini calls are replaced with fakes)."""
from fastapi.testclient import TestClient

from buildregs import api, ask, evaluate


def test_health():
    assert TestClient(api.app).get("/health").json() == {"status": "ok"}


def test_home_page_and_its_files_load():
    client = TestClient(api.app)
    assert "BuildRegs Assistant" in client.get("/").text
    for name in ("style.css", "app.js", "barlow-400.woff2"):
        assert client.get(f"/static/{name}").status_code == 200


def test_quota_error_gives_clean_message(monkeypatch):
    def out_of_quota(q):
        raise SystemExit("Daily Gemini quota used up.")
    monkeypatch.setattr(ask, "answer", out_of_quota)
    r = TestClient(api.app).post("/ask", json={"question": "Minimum escape stair width?"})
    assert r.status_code == 503 and "quota" not in r.text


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


def test_check_questions_catches_mistakes(monkeypatch, tmp_path):
    from buildregs import config
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    (tmp_path / "ADB.pdf").write_bytes(b"")
    rows = [
        {"question": "q1", "expected_answer": "TODO", "expected_doc": "TODO", "expected_page": "TODO"},
        {"question": "q2", "expected_answer": "1000mm", "expected_doc": "ADX", "expected_page": "4"},
        {"question": "q3", "expected_answer": "1000mm", "expected_doc": "ADB", "expected_page": "p4"},
        {"question": "q4", "expected_answer": "1000mm", "expected_doc": "ADB", "expected_page": "4"},
        {"question": "q5", "expected_answer": "", "expected_doc": "", "expected_page": ""},
    ]
    problems = evaluate.check_questions(rows)
    assert len(problems) == 3
    assert "Row 2" in problems[0] and "Row 3" in problems[1] and "Row 4" in problems[2]


def test_find(monkeypatch, tmp_path):
    from buildregs import config, find
    monkeypatch.setattr(config, "CHUNKS_FILE", tmp_path / "c.jsonl")
    config.CHUNKS_FILE.write_text(
        '{"id": "a", "doc": "ADB", "page": 7, "text": "Smoke alarms should be fitted in the circulation space."}\n'
        '{"id": "b", "doc": "ADL", "page": 2, "text": "U-value of walls"}\n', encoding="utf-8")
    hits = find.search("smoke ALARM")
    assert len(hits) == 1 and hits[0]["page"] == 7
    assert find.search("u-value", doc_filter="adb") == []


def test_evaluation_resumes(monkeypatch, tmp_path):
    from buildregs import config
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    monkeypatch.setattr(evaluate, "QUESTIONS", tmp_path / "q.csv")
    monkeypatch.setattr(evaluate, "RESULTS", tmp_path / "r.csv")
    monkeypatch.setattr(evaluate, "PROGRESS", tmp_path / "p.jsonl")
    evaluate.QUESTIONS.write_text("question,expected_answer,expected_doc,expected_page\nq1,,,\nq2,,,\nq3,,,\n", encoding="utf-8")
    calls = []

    def fake_one(q):
        calls.append(q["question"])
        if q["question"] == "q2" and len(calls) == 2:
            raise SystemExit("quota")              # simulate stopping halfway on the first run
        return {"question": q["question"], "expected_answer": "", "answer": "I can't find this in the documents I have.",
                "top_sources": "", "expected_doc": "", "retrieval_hit": False, "judged_correct": False, "refused": True}

    monkeypatch.setattr(evaluate, "evaluate_one", fake_one)
    monkeypatch.setattr("sys.argv", ["evaluate"])
    try:
        evaluate.main()
    except SystemExit:
        pass
    evaluate.main()                                 # second run continues
    assert calls == ["q1", "q2", "q2", "q3"]        # q1 was not redone
    assert evaluate.RESULTS.exists()


def test_refusal_detects_curly_apostrophe():
    assert evaluate.is_refusal("I can’t find this in the documents I have.")


def test_llm_waits_and_retries_on_rate_limit(monkeypatch):
    from buildregs import llm, embed
    attempts = []

    class FakeModels:
        def generate_content(self, **kw):
            attempts.append(1)
            if len(attempts) == 1:
                raise Exception("429 RESOURCE_EXHAUSTED ... Please retry in 3.5s.")
            return type("R", (), {"text": "ok"})()

    monkeypatch.setattr(embed, "client", lambda: type("C", (), {"models": FakeModels()})())
    slept = []
    monkeypatch.setattr(llm.time, "sleep", lambda s: slept.append(s))
    assert llm.generate("hi") == "ok"
    assert len(attempts) == 2 and slept and slept[-1] >= 5


def test_llm_stops_on_daily_limit(monkeypatch):
    import pytest
    from buildregs import llm, embed

    class FakeModels:
        def generate_content(self, **kw):
            raise Exception("429 RESOURCE_EXHAUSTED requests per day limit exceeded")

    monkeypatch.setattr(embed, "client", lambda: type("C", (), {"models": FakeModels()})())
    with pytest.raises(SystemExit, match="Daily"):
        llm.generate("hi")


def test_multiple_expected_pages():
    sources = [{"doc": "ADB", "page": 47}]
    assert evaluate.page_hit(sources, "ADB", "43;47")
    assert not evaluate.page_hit(sources, "ADB", "43;50")
    ok = {"question": "q", "expected_answer": "1000mm", "expected_doc": "", "expected_page": ""}
    assert evaluate.parse_pages("43; 47") == [43, 47]


def test_parse_pages_formats():
    p = evaluate.parse_pages
    assert p("43") == [43]
    assert p("43;47") == [43, 47]
    assert p("43, 44, 45, 47") == [43, 44, 45, 47]
    assert p("43 47") == [43, 47]
    assert p("88-90") == [88, 89, 90]
    assert p("14; 88–90") == [14, 88, 89, 90]
    assert p("88 - 90") == [88, 89, 90]
    assert p("page 4") == []          # unreadable -> reported, not half-read
    assert p("90-88") == [] and p("1-500") == []
    assert p("") == []
