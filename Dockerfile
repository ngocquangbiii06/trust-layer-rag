FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
# The legal texts are searched with the frozen configuration (BM25: no model, no download).
COPY eval/frozen_config.json ./eval/frozen_config.json

# Bake the embedding model into the image so the container starts without a download.
RUN python -c "from fastembed import TextEmbedding; \
TextEmbedding('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', cache_dir='/app/models_cache')"

# Ingestion CLI (`python -m pipeline`) and helper scripts, the container smoke test among them.
# Copied after the model step so that editing them does not download the model again.
COPY pipeline ./pipeline
COPY scripts ./scripts

RUN useradd --create-home appuser && mkdir -p /app/storage && chown -R appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

# GROQ_API_KEY is read from the environment when present; without it the offline baseline answers.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
