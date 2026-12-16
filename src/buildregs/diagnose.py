"""Diagnose retrieval ranks and verify audited evidence without API calls.

Run: python -m buildregs.diagnose

Text evidence is checked using evidence_quote from eval/questions.csv. Rows
backed by a diagram are labelled for visual review and are not counted as text
matches.
"""
import csv
import unicodedata

from pypdf import PdfReader

from . import config
from .ask import fuse, vector_search
from .evaluate import parse_pages
from .keyword import index

QUESTIONS = config.ROOT / "eval" / "questions.csv"
DEPTH = 30


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    return " ".join(text.split())


def quote_status(question: dict, pages_by_doc: dict[str, dict[int, str]]) -> str:
    kind = question.get("evidence_type", "text").strip()
    if kind in {"visual_diagram", "visual_text_layer_mismatch"}:
        return "visual review"
    quote = question.get("evidence_quote", "").strip()
    doc = question.get("expected_doc", "").strip()
    pages = parse_pages(question.get("evidence_page", "") or question.get("expected_page", ""))
    if not quote or not doc or not pages:
        return "missing quote/pages"
    page_texts = pages_by_doc.get(doc, {})
    parts = [part.strip() for part in quote.split("||") if part.strip()]
    if not parts:
        return "missing quote"
    for part in parts:
        needle = normalize(part)
        if not any(needle in normalize(page_texts.get(page, "")) for page in pages):
            return "quote not found"
    return "quote found"


def rank_of(results: list[dict], doc: str, pages: list[int]) -> int | None:
    for rank, result in enumerate(results, start=1):
        if result["doc"] == doc and any(abs(int(result["page"]) - page) <= 1 for page in pages):
            return rank
    return None


def load_page_texts() -> dict[str, dict[int, str]]:
    page_texts = {}
    for pdf in config.RAW_DIR.glob("*.pdf"):
        reader = PdfReader(str(pdf))
        page_texts[pdf.stem] = {
            number: page.extract_text() or ""
            for number, page in enumerate(reader.pages, start=1)
        }
    return page_texts


def main() -> None:
    with QUESTIONS.open(encoding="utf-8-sig") as source:
        answerable = [q for q in csv.DictReader(source) if q["expected_doc"].strip()]
    rows = [q for q in answerable if parse_pages(q["expected_page"])]
    skipped = [q for q in answerable if not parse_pages(q["expected_page"])]
    if skipped:
        print(f"WARNING: {len(skipped)} answerable row(s) skipped because expected_page cannot be read:")
        for question in skipped:
            print(f"  '{question['expected_page']}' <- {question['question'][:70]}")
    page_texts = load_page_texts()
    fmt = lambda rank: f"#{rank}" if rank else "miss"
    print(f"{'row':<4}{'vector':>8}{'keyword':>9}{'hybrid':>8}  evidence quote       question")
    totals = {"vector": 0, "keyword": 0, "hybrid": 0, "quote_found": 0}
    for number, question in enumerate(rows, start=1):
        doc = question["expected_doc"].strip()
        pages = parse_pages(question["expected_page"])
        vector = vector_search(question["question"], DEPTH)
        keyword = index().search(question["question"], DEPTH)
        hybrid = fuse([vector, keyword], DEPTH)
        ranks = {
            "vector": rank_of(vector, doc, pages),
            "keyword": rank_of(keyword, doc, pages),
            "hybrid": rank_of(hybrid, doc, pages),
        }
        for method, rank in ranks.items():
            if rank and rank <= config.TOP_K:
                totals[method] += 1
        evidence = quote_status(question, page_texts)
        if evidence == "quote found":
            totals["quote_found"] += 1
        print(f"{number:<4}{fmt(ranks['vector']):>8}{fmt(ranks['keyword']):>9}{fmt(ranks['hybrid']):>8}  {evidence:<20}  {question['question'][:60]}")
    total = len(rows)
    print(f"\nChecked retrieval for {total} of {len(answerable)} answerable rows.")
    print(f"Found in top {config.TOP_K} chunks: vector {totals['vector']}/{total}, keyword {totals['keyword']}/{total}, hybrid {totals['hybrid']}/{total}.")
    print(f"Exact text quotes found: {totals['quote_found']}/{total}. Diagram-backed evidence is labelled visual review.")


if __name__ == "__main__":
    main()
