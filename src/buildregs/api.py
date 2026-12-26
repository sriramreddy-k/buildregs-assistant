"""Step 5: a web API so any app (or website) can ask questions.

Run locally:  uvicorn buildregs.api:app --reload
Then open:    http://127.0.0.1:8000        (the web page, in the web/ folder)
              http://127.0.0.1:8000/docs   (FastAPI's test page)
"""
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ask

app = FastAPI(title="BuildRegs Assistant", version="0.2.0",
              description="Answers questions about the UK Building Regulations Approved Documents, with citations.")
WEB = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=WEB), name="static")


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=500, examples=["What is the minimum width of an escape stair?"])


class Source(BaseModel):
    doc: str
    page: int
    score: float
    text: str


class Answer(BaseModel):
    answer: str
    sources: list[Source]


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/ask", response_model=Answer)
def ask_question(q: Question) -> Answer:
    try:
        return Answer(**ask.answer(q.question))
    except SystemExit as err:
        # llm.py and embed.py raise SystemExit (quota used up, bad key). `except Exception` does not catch it.
        logging.error("Gemini unavailable: %s", err)
        raise HTTPException(status_code=503, detail="The assistant is unavailable right now. Please try again later.")
    except Exception:
        logging.exception("Answering failed")
        raise HTTPException(status_code=502, detail="Answering failed. Please try again.")
