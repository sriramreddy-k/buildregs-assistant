"""Helper for writing evaluation questions: search the PDFs' text for a word or phrase.

Shows the document name and page for each match, so you can fill in eval/questions.csv
and then check the page in the real PDF.

Run:  python -m buildregs.find "smoke alarm"
      python -m buildregs.find "u-value" --doc Approved_Document_L_Volume_1
"""
import json
import re
import sys

from . import config


def search(phrase: str, doc_filter: str = "", limit: int = 10) -> list[dict]:
    if not config.CHUNKS_FILE.exists():
        raise SystemExit("chunks.jsonl not found. Run `python -m buildregs.ingest` first.")
    pattern = re.compile(re.escape(phrase), re.IGNORECASE)
    hits, seen = [], set()
    with config.CHUNKS_FILE.open(encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            if doc_filter and doc_filter.lower() not in c["doc"].lower():
                continue
            m = pattern.search(c["text"])
            if not m or (c["doc"], c["page"]) in seen:      # one hit per page is enough
                continue
            seen.add((c["doc"], c["page"]))
            start, end = max(0, m.start() - 120), min(len(c["text"]), m.end() + 180)
            snippet = c["text"][start:end].replace("\n", " ")
            hits.append({"doc": c["doc"], "page": c["page"], "snippet": snippet})
            if len(hits) >= limit:
                break
    return hits


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit('Usage: python -m buildregs.find "phrase" [--doc part_of_file_name]')
    doc = ""
    if "--doc" in args:
        i = args.index("--doc")
        doc = args[i + 1] if i + 1 < len(args) else ""
        args = args[:i] + args[i + 2:]
    phrase = " ".join(args)
    hits = search(phrase, doc)
    if not hits:
        print(f'No matches for "{phrase}". Try a shorter or different word.')
    for h in hits:
        print(f"\n{h['doc']}  |  page {h['page']}\n  ...{h['snippet']}...")
    print(f"\n{len(hits)} page(s) shown. Open the PDF at that page to confirm before using it.")


if __name__ == "__main__":
    main()
