"""Step 4: measure how good the assistant is, using eval/questions.csv.

Three numbers:
  1. Retrieval hit rate  - did the right page appear in the top 5 chunks?
  2. Answer accuracy     - does the answer match the expected answer? (judged by Gemini, then check a sample yourself)
  3. Refusal accuracy    - for questions the documents can't answer, did it correctly say "I can't find this"?

Rows with an empty expected_doc are "should refuse" questions (e.g. "What is the capital of France?").

Run:        python -m buildregs.evaluate
Start over: python -m buildregs.evaluate --fresh

Progress is saved after every question (eval/progress.jsonl). If it stops because of the
free-tier limit, run the same command again and it continues where it stopped.
Writes every answer to eval/results.csv so you can check them by hand.
"""
import csv
import json
import re
import sys

from . import config
from .ask import REFUSAL, answer, retrieve

QUESTIONS = config.ROOT / "eval" / "questions.csv"
RESULTS = config.ROOT / "eval" / "results.csv"
PROGRESS = config.ROOT / "eval" / "progress.jsonl"

JUDGE_PROMPT = """You are grading an assistant's answer against a reference answer.
Reply with exactly one word: CORRECT if the assistant's answer contains the key facts of the reference
(same figures and meaning, wording can differ), otherwise INCORRECT.

Question: {q}
Reference answer: {ref}
Assistant answer: {ans}"""


def check_questions(questions: list[dict]) -> list[str]:
    """Catch half-filled rows before spending API calls. Returns a list of problems (empty = all good)."""
    known_docs = {p.stem for p in config.RAW_DIR.glob("*.pdf")}
    problems = []
    for n, q in enumerate(questions, start=2):  # row 1 is the header
        ans, doc, page = q["expected_answer"].strip(), q["expected_doc"].strip(), q["expected_page"].strip()
        if "TODO" in (ans, doc, page):
            problems.append(f"Row {n}: still has TODO. Fill it in, or delete the row if you can't find the answer.")
        elif not doc and (ans or page):
            problems.append(f"Row {n}: has an answer but no expected_doc.")
        elif doc:
            if not ans:
                problems.append(f"Row {n}: expected_answer is empty.")
            if page and not parse_pages(page):
                problems.append(f"Row {n}: can't read expected_page '{page}'. Use 43, or 43;47, or a range 88-90.")
            if known_docs and doc not in known_docs:
                problems.append(f"Row {n}: '{doc}' is not a PDF in data/raw (use the file name without .pdf).")
    return problems


PAGE_PART = re.compile(r"^(\d+)(?:-(\d+))?$")


def parse_pages(page: str) -> list[int]:
    """Accepts '43', '43;47', '43, 47', '43 47' and ranges '88-90' / '88\u201390'.
    Returns [] if any part is not understood, so bad values are reported instead of half-read."""
    pages = []
    page = re.sub(r"\s*[-\u2013]\s*", "-", page.strip())     # "88 - 90" / "88\u201390" -> "88-90"
    for part in re.split(r"[;,\s]+", page):
        part = part.strip()
        if not part:
            continue
        m = PAGE_PART.match(part)
        if not m:
            return []
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if hi < lo or hi - lo > 20:
            return []
        pages.extend(range(lo, hi + 1))
    return sorted(set(pages))


def page_hit(sources: list[dict], doc: str, page: str) -> bool:
    pages = parse_pages(page)
    for s in sources:
        if s["doc"] != doc:
            continue
        if not pages or any(abs(int(s["page"]) - p) <= 1 for p in pages):   # allow +/- 1 page (text often runs over)
            return True
    return False


def judge(q: str, ref: str, ans: str) -> bool:
    from .llm import generate
    verdict = generate(JUDGE_PROMPT.format(q=q, ref=ref, ans=ans), temperature=0, model=config.JUDGE_MODEL)
    return verdict.strip().upper().startswith("CORRECT")


def is_refusal(text: str) -> bool:
    return REFUSAL in text.lower().replace("\u2019", "'")


def load_progress() -> dict:
    if not PROGRESS.exists():
        return {}
    with PROGRESS.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return {r["question"]: r for r in rows}


def evaluate_one(q: dict) -> dict:
    sources = retrieve(q["question"])
    result = answer(q["question"], sources=sources)
    refused = is_refusal(result["answer"])
    doc = q["expected_doc"].strip()
    return {
        "question": q["question"],
        "expected_answer": q["expected_answer"],
        "answer": result["answer"].strip(),
        "top_sources": "; ".join(f"{s['doc']} p{s['page']}" for s in sources),
        "expected_doc": doc,
        "retrieval_hit": page_hit(sources, doc, q["expected_page"].strip()) if doc else False,
        "judged_correct": ((not refused) and judge(q["question"], q["expected_answer"], result["answer"])) if doc else False,
        "refused": refused,
    }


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
    problems = check_questions(questions)
    if problems:
        raise SystemExit("Fix eval/questions.csv first:\n  " + "\n  ".join(problems))

    if "--fresh" in sys.argv and PROGRESS.exists():
        PROGRESS.unlink()
    done = load_progress()
    todo = [q for q in questions if q["question"] not in done]
    print(f"{len(questions) - len(todo)} already done, {len(todo)} to go "
          f"(about {config.GEN_PER_MINUTE} Gemini calls a minute, 2 per answerable question)")

    for q in todo:
        row = evaluate_one(q)
        done[q["question"]] = row
        with PROGRESS.open("a", encoding="utf-8") as f:   # saved straight away, so nothing is lost
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{len(done)}/{len(questions)}  hit={row['retrieval_hit']}  correct={row['judged_correct']}  refused={row['refused']}")

    rows = [done[q["question"]] for q in questions]
    with RESULTS.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) + ["my_check"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nRESULTS  (retrieval={config.RETRIEVAL}, top_k={config.TOP_K}, embeddings={config.EMBED_PROVIDER})")
    for k, v in score(rows).items():
        print(f"  {k}: {v}")
    print(f"\nAll answers saved to {RESULTS}. Check at least 10 by hand in the my_check column.")


if __name__ == "__main__":
    main()
