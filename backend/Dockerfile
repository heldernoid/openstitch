FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf

WORKDIR /app

# The base image is behind on security updates more often than not.
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/*

# uv installs everything, so the older tools that come with the image aren't needed after this.
RUN pip install --no-cache-dir uv==0.13.15 && pip uninstall -y setuptools wheel pip \
    && rm -rf /usr/local/lib/python3.11/ensurepip

ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH PLAYWRIGHT_BROWSERS_PATH=/opt/browsers

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# The agent looks at what it draws, in this browser.
RUN playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*

COPY src/ ./src/

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "7001"]
