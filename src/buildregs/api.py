"""Step 5: a web API so any app (or website) can ask questions.

Run locally:  uvicorn buildregs.api:app --reload
Then open:    http://127.0.0.1:8000/docs   (FastAPI gives you a test page for free)
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import ask

app = FastAPI(title="BuildRegs Assistant", version="0.2.0",
              description="Answers questions about the UK Building Regulations Approved Documents, with citations.")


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


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/ask", response_model=Answer)
def ask_question(q: Question) -> Answer:
    try:
        return Answer(**ask.answer(q.question))
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Answering failed: {err}")
