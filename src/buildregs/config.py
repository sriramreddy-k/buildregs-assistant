"""Central settings. Values come from the .env file so nothing secret lives in the code."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env", override=True)

RAW_DIR = ROOT / "data" / "raw"            # put the gov.uk Approved Document PDFs here
CHUNKS_FILE = ROOT / "data" / "chunks.jsonl"
CHROMA_DIR = ROOT / "data" / "chroma"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# "local" = free model on your laptop (no limits). "gemini" = Gemini embeddings (free tier: 1,000 a day).
EMBED_PROVIDER = os.getenv("EMBED_PROVIDER", "local").lower()
COLLECTION = f"approved_documents_{EMBED_PROVIDER}"   # separate DB per provider: their vectors are different sizes
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-2.5-flash")

CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))        # characters per chunk
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))  # characters shared between neighbouring chunks
TOP_K = int(os.getenv("TOP_K", "5"))                    # chunks retrieved per question
