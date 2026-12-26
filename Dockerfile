# Small Python image
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PORT=8080

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download the local embedding model (about 80 MB) while building,
# so the first question after a cold start isn't slow.
RUN python -c "from chromadb.utils.embedding_functions import DefaultEmbeddingFunction as F; F()(['warm up'])"

# Code plus the vector database you built with `python -m buildregs.store`
COPY src ./src
COPY data/chroma ./data/chroma

# The API key is NOT copied in. Cloud Run passes it at run time from Secret Manager.
CMD ["sh", "-c", "uvicorn buildregs.api:app --host 0.0.0.0 --port ${PORT}"]
