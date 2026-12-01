FROM python:3.12-slim

# FFmpeg/ffprobe para o Motor de Cortes e o Studio IA.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --extra postgres --extra celery --no-install-project

COPY app ./app

RUN useradd --create-home autoclips && mkdir -p /storage && chown autoclips /storage
USER autoclips

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
