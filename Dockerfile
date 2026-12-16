# The app as one container for Google Cloud Run (Phase 5). Build:
#   docker build -t sdi .            (or: gcloud builds submit, see docs/DEPLOY.md)
# Run locally:
#   docker run -p 8080:8080 -e GROQ_API_KEY=... sdi     -> http://127.0.0.1:8080
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/models

WORKDIR /app

# 1. torch from PyTorch's CPU-only index, before anything else. Installed the usual way,
#    pip would pull the CUDA build (several GB) that Cloud Run, with no GPU, can't use.
#    The same version the project is tested with locally.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0

# 2. The app and its dependencies (the "ml" extra adds sentence-transformers; it finds
#    torch already installed and keeps the CPU build).
COPY pyproject.toml .
COPY app ./app
RUN pip install ".[ml]"

# 3. The embedding model, downloaded now so a cold start never fetches it (about 470 MB).
ARG EMBED_MODEL=intfloat/multilingual-e5-small
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBED_MODEL}')"

# 4. At runtime: never go to the network for the model; data in /tmp, which on Cloud Run
#    lives in the instance's memory and is lost when it stops (see PLAN.md, Hosting notes).
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    EMBED_MODEL=${EMBED_MODEL} \
    CHROMA_DIR=/tmp/data/chroma \
    SQLITE_PATH=/tmp/data/data.sqlite \
    PORT=8080

# Run as an ordinary user, not root.
RUN useradd --create-home appuser && mkdir -p /tmp/data && chown appuser /tmp/data
USER appuser

EXPOSE 8080
# One worker: the stores and the rate limits live in this one process (max instances = 1).
# --proxy-headers: Cloud Run sits behind Google's proxy, so without it every request
# would seem to come from the proxy's address and share one rate limit.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
