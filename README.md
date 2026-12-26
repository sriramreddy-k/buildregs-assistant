# BuildRegs Assistant

Ask questions about the UK Building Regulations (England) Approved Documents and get short answers with page-level citations.

Built for a real use case: helping an interior design and construction team check regulations quickly without searching long PDFs.

**Live demo:** https://buildregs-849605359478.europe-west1.run.app (type a question or pick a measurement from the drawing). The first request can be slow while the service starts. It runs on the Gemini free tier, so it may be unavailable if the daily limit is used up.

It covers six documents: Approved Documents B, L and M, volumes 1 and 2 of each (3,235 text chunks).

## How it works

```
PDFs ──► ingest.py ──► chunks (doc + page) ──► store.py ──► local embeddings ──► Chroma vector DB
                                                                                      │
question ──► ask.py ──► embed question ──► top 8 similar chunks ──► Gemini answers ONLY from them, with [citations]
```

**Retrieval-augmented generation (RAG):** the model only sees the retrieved passages, so every answer can be traced to a document and page, and it is told to say "I can't find this" instead of guessing.

## Tech

Python · Gemini 2.5 Flash (answers) · all-MiniLM-L6-v2 (local embeddings) · Chroma (vector database) · FastAPI · Docker · Google Cloud Run · pypdf · pytest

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
uvicorn buildregs.api:app --reload  # web page at http://127.0.0.1:8000, API docs at /docs
pytest                            # tests (no API key needed)
```

## Docker

Build the vector store first (`python -m buildregs.store`), then:

```powershell
docker build -t buildregs .
docker run -p 8080:8080 --env-file .env buildregs
```

The API key is passed at run time with `--env-file`. It is never copied into the image.

## Deployment (Google Cloud Run)

The service runs on Cloud Run with 1 GiB of memory and at most one instance. The Gemini key is stored in Secret Manager. Build the vector store first, then:

```powershell
gcloud run deploy buildregs --source . --region europe-west1 --memory 1Gi --max-instances 1 --allow-unauthenticated "--set-secrets=GEMINI_API_KEY=gemini-api-key:latest"
```

`.gcloudignore` controls what is uploaded: the vector store is included, `.env` is not. Package versions are pinned because an unpinned build picked up `tokenizers` 1.0, which does not work with `chromadb` 1.5.9.

## Roadmap

- [x] PDF ingestion with page-aware chunking
- [x] Local embeddings + Chroma vector store
- [x] Grounded answers with citations and "can't find" fallback
- [x] Evaluation script: retrieval hit rate, answer accuracy (LLM-as-judge) and refusal accuracy
- [x] Audited benchmark v2: 25 answerable questions and five refusal controls
- [x] FastAPI endpoint with request validation
- [x] Dockerfile
- [x] Deployed to Google Cloud Run
- [x] Web page with clickable sources

## Results

### Audited benchmark v2

The benchmark contains 25 answerable questions and five out-of-scope refusal controls. Its answer key was checked against the supplied PDF editions, with a change log and page-level evidence quotes. Text-only results exclude Q6 and Q20 from the answerable subset because their relevant information is presented in diagrams. They remain included in the full 25-question totals and are tracked as known diagram-handling limitations.

| Retrieval setting | Answerable subset | Retrieval hits | LLM-judged answer accuracy |
|---|---:|---:|---:|
| Top 5 | All 25 | 23/25 (92.0%) | 17/25 (68.0%) |
| Top 5 | Text-answerable 23 | 21/23 (91.3%) | 16/23 (69.6%) |
| Top 8 | All 25 | 24/25 (96.0%) | 19/25 (76.0%) |
| Top 8 | Text-answerable 23 | 22/23 (95.7%) | 18/23 (78.3%) |

Both runs correctly refused all five out-of-scope questions (5/5, 100%). Retrieval hit rate accepts a source page within one PDF page of an audited gold page. Answer accuracy is judged by Gemini against the reference answer, so it is an automated metric and should be interpreted with the saved row-level answers and manual checks.

The runs used vector retrieval, local embeddings and Gemini 2.5 Flash for answer generation and judging. The only configuration difference was TOP_K, set to 5 and 8. The repository `.env` had no TOP_K entry during these runs.

The benchmark reflects the supplied PDF editions, including editions from different publication years. These measurements are specific to that corpus and are not advice on which regulations apply to a current building project. The original answer key is preserved as `eval/questions_v1_original.csv`. Pre-audit results remain in `eval/results_v1_original.csv` and the original top-5/top-8 vector runs in `eval/results_vector_top5.csv` and `eval/results_vector_top8.csv`.

## Disclaimer

Answers are guidance only, not legal or professional advice. Always check the official documents.

Contains public sector information licensed under the Open Government Licence v3.0.
