# Small Python image
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PORT=8080

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code plus the vector database you built with `python -m buildregs.store`
COPY src ./src
COPY data/chroma ./data/chroma

# The API key is NOT copied in. It is passed at run time (see README).
CMD ["sh", "-c", "uvicorn buildregs.api:app --host 0.0.0.0 --port ${PORT}"]
