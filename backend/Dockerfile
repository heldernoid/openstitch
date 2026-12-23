FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl libatomic1 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH PLAYWRIGHT_BROWSERS_PATH=/opt/browsers

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# The agent looks at what it draws, in this browser.
RUN playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*

COPY src/ ./src/

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "7001"]
