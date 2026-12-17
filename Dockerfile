FROM python:3.12.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY scripts ./scripts
COPY evaluation ./evaluation
COPY data/reviewed_skills ./data/reviewed_skills

RUN pip install --no-cache-dir uv==0.9.21 \
    && uv sync --frozen --no-dev

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data/index \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "--factory", "course_planner.web.main:create_production_app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
