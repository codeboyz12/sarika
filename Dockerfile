# Reproducible environment for the Sarika experiment pipeline.
# The image pins the *environment* only (Python + dependencies).
# Code, raw data and outputs are bind-mounted at runtime; each run records the
# git commit hash in its metadata, so results map to an exact code version.
FROM python:3.11.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Build:  docker build -t sarika .
# Run:    docker run --rm \
#           -v "$PWD/src:/app/src" -v "$PWD/data:/data" -v "$PWD/outputs:/outputs" \
#           sarika python -m src.<module> ...
CMD ["python", "--version"]
