# BuildRegs Assistant

Ask questions about the UK Building Regulations (England) Approved Documents and get short answers with page-level citations.

Built for a real use case: helping an interior design and construction team check regulations quickly without searching long PDFs.

> Status: Week 2 of 4. RAG pipeline, evaluation script, FastAPI endpoint and Dockerfile are in place. Cloud deployment and a web page are next.

## How it works

```
PDFs ──► ingest.py ──► chunks (doc + page) ──► store.py ──► Gemini embeddings ──► Chroma vector DB
                                                                                       │
question ──► ask.py ──► embed question ──► top 5 similar chunks ──► Gemini answers ONLY from them, with [citations]
```

**Retrieval-augmented generation (RAG):** the model only sees the retrieved passages, so every answer can be traced to a document and page, and it is told to say "I can't find this" instead of guessing.

## Tech

Python · Gemini API (embeddings + generation) · Chroma (vector database) · FastAPI · Docker · pypdf · pytest

## Setup (Windows)

```powershell
git clone https://github.com/sriramreddy-k/buildregs-assistant.git
cd buildregs-assistant
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then open .env and paste your Gemini API key
```

On macOS/Linux use `source .venv/bin/activate` and `cp` instead of `copy`.

Download the Approved Document PDFs from gov.uk (Approved Documents collection) into `data/raw/`. Start with three, for example Part B (fire safety), Part L (conservation of fuel and power) and Part M (access).

## Run

```powershell
$env:PYTHONPATH="src"             # macOS/Linux: export PYTHONPATH=src
python -m buildregs.ingest        # PDFs -> chunks
python -m buildregs.store         # chunks -> embeddings -> vector DB
python -m buildregs.ask "What is the minimum width of an escape stair?"
python -m buildregs.evaluate      # scores the assistant on eval/questions.csv
uvicorn buildregs.api:app --reload  # API, then open http://127.0.0.1:8000/docs
pytest                            # tests (no API key needed)
```

## Docker

Build the vector store first (`python -m buildregs.store`), then:

```powershell
docker build -t buildregs .
docker run -p 8080:8080 --env-file .env buildregs
```

The API key is passed at run time with `--env-file`. It is never copied into the image.

## Roadmap

- [x] PDF ingestion with page-aware chunking
- [x] Gemini embeddings + Chroma vector store
- [x] Grounded answers with citations and "can't find" fallback
- [x] Evaluation script: retrieval hit rate, answer accuracy (LLM-as-judge) and refusal accuracy
- [ ] 30 real evaluation questions, with results below
- [x] FastAPI endpoint with request validation
- [x] Dockerfile
- [ ] Deploy to Google Cloud Run
- [ ] Simple web page

## Results

_To be added after evaluation (Week 2). Only real, measured numbers go here._

## Disclaimer

Answers are guidance only, not legal or professional advice. Always check the official documents.

Contains public sector information licensed under the Open Government Licence v3.0.
