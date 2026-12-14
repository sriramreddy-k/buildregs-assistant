"""Step 1: read the PDFs and split them into overlapping chunks, keeping the document name and page number.

Run:  python -m buildregs.ingest
"""
import json
import re
from pathlib import Path

from pypdf import PdfReader

from . import config


def clean(text: str) -> str:
    text = text.replace("­", "")              # soft hyphens
    text = re.sub(r"-\n(\w)", r"\1", text)          # words broken across lines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_text(text: str, size: int, overlap: int) -> list[str]:
    """Split text into chunks of about `size` characters, preferring to cut at paragraph or sentence ends."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "))
            if cut > size * 0.5:                     # only cut early if we keep at least half a chunk
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_pdf(path: Path, size: int, overlap: int) -> list[dict]:
    reader = PdfReader(str(path))
    records = []
    for page_no, page in enumerate(reader.pages, start=1):
        text = clean(page.extract_text() or "")
        if len(text) < 50:                           # skip blank or cover-only pages
            continue
        for i, piece in enumerate(split_text(text, size, overlap)):
            records.append({
                "id": f"{path.stem}-p{page_no}-c{i}",
                "doc": path.stem,
                "page": page_no,
                "text": piece,
            })
    return records


def main() -> None:
    pdfs = sorted(config.RAW_DIR.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDFs found in {config.RAW_DIR}. Download the Approved Documents first (see README).")
    all_records = []
    for pdf in pdfs:
        records = chunk_pdf(pdf, config.CHUNK_SIZE, config.CHUNK_OVERLAP)
        print(f"{pdf.name}: {len(records)} chunks")
        all_records.extend(records)
    config.CHUNKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with config.CHUNKS_FILE.open("w", encoding="utf-8") as f:
        for r in all_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Saved {len(all_records)} chunks to {config.CHUNKS_FILE}")


if __name__ == "__main__":
    main()
