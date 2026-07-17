FROM python:3.14-slim-bookworm AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
    libchromaprint-tools \
    ffmpeg

WORKDIR /mnt

COPY pyproject.toml .

ENTRYPOINT ["python3"]


# 本番環境, ステージング環境
FROM base AS application

RUN mkdir src && pip install --upgrade pip && pip install --no-cache-dir -e "."

ENTRYPOINT ["uvicorn"]
CMD ["main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]


# 開発環境 (VS Code devcontainer)
FROM base AS devcontainer

RUN mkdir src \
  && pip install --upgrade pip \
  && pip install --no-cache-dir -e ".[dev]"
