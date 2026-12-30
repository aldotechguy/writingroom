FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src

ENV PYTHONPATH=/app/src
EXPOSE 8080

CMD ["uv", "run", "--no-dev", "uvicorn", "writingroom.main:app", "--host", "0.0.0.0", "--port", "8080"]
