"""Step 4: measure how good the assistant is, using eval/questions.csv.

Three numbers:
  1. Retrieval hit rate  - did the right page appear in the top 5 chunks?
  2. Answer accuracy     - does the answer match the expected answer? (judged by Gemini, then check a sample yourself)
  3. Refusal accuracy    - for questions the documents can't answer, did it correctly say "I can't find this"?

Rows with an empty expected_doc are "should refuse" questions (e.g. "What is the capital of France?").

Run:  python -m buildregs.evaluate
Writes every answer to eval/results.csv so you can check them by hand.
"""
import csv
import time

from google.genai import types

from . import config
from .ask import REFUSAL, answer, retrieve

QUESTIONS = config.ROOT / "eval" / "questions.csv"
RESULTS = config.ROOT / "eval" / "results.csv"

JUDGE_PROMPT = """You are grading an assistant's answer against a reference answer.
Reply with exactly one word: CORRECT if the assistant's answer contains the key facts of the reference
(same figures and meaning, wording can differ), otherwise INCORRECT.

Question: {q}
Reference answer: {ref}
Assistant answer: {ans}"""


def page_hit(sources: list[dict], doc: str, page: str) -> bool:
    for s in sources:
        if s["doc"] != doc:
            continue
        if not page or abs(int(s["page"]) - int(page)) <= 1:   # allow +/- 1 page (text often runs over)
            return True
    return False


def judge(q: str, ref: str, ans: str) -> bool:
    from .embed import client
    resp = client().models.generate_content(
        model=config.CHAT_MODEL,
        contents=JUDGE_PROMPT.format(q=q, ref=ref, ans=ans),
        config=types.GenerateContentConfig(temperature=0),
    )
    return resp.text.strip().upper().startswith("CORRECT")


def score(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r["expected_doc"]]
    unanswerable = [r for r in rows if not r["expected_doc"]]
    pct = lambda n, d: round(100 * n / d, 1) if d else None
    return {
        "questions": len(rows),
        "retrieval_hit_rate_%": pct(sum(r["retrieval_hit"] for r in answerable), len(answerable)),
        "answer_accuracy_%": pct(sum(r["judged_correct"] for r in answerable), len(answerable)),
        "refusal_accuracy_%": pct(sum(r["refused"] for r in unanswerable), len(unanswerable)),
    }


def main() -> None:
    with QUESTIONS.open(encoding="utf-8") as f:
        questions = [q for q in csv.DictReader(f) if q["question"].strip() and not q["question"].startswith("Example:")]
    if not questions:
        raise SystemExit("Add your questions to eval/questions.csv first (delete the Example row).")

    rows = []
    for i, q in enumerate(questions, start=1):
        sources = retrieve(q["question"])
        result = answer(q["question"], sources=sources)
        refused = REFUSAL in result["answer"].lower()
        doc = q["expected_doc"].strip()
        row = {
            "question": q["question"],
            "expected_answer": q["expected_answer"],
            "answer": result["answer"].strip(),
            "top_sources": "; ".join(f"{s['doc']} p{s['page']}" for s in sources),
            "expected_doc": doc,
            "retrieval_hit": page_hit(sources, doc, q["expected_page"].strip()) if doc else False,
            "judged_correct": (not refused) and judge(q["question"], q["expected_answer"], result["answer"]) if doc else False,
            "refused": refused,
        }
        rows.append(row)
        print(f"{i}/{len(questions)}  hit={row['retrieval_hit']}  correct={row['judged_correct']}  refused={refused}")
        time.sleep(1)  # be gentle with free-tier rate limits

    with RESULTS.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) + ["my_check"])
        writer.writeheader()
        writer.writerows(rows)

    print("\nRESULTS")
    for k, v in score(rows).items():
        print(f"  {k}: {v}")
    print(f"\nAll answers saved to {RESULTS}. Check at least 10 by hand in the my_check column.")


if __name__ == "__main__":
    main()
