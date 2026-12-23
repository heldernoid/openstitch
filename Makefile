.PHONY: up down logs pull-models dev-backend dev-frontend typecheck lint test scan check

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

pull-models:
	ollama pull qwen3.5:4b

dev-backend:
	cd backend && uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 7001

dev-frontend:
	cd frontend && pnpm dev

typecheck:
	cd frontend && pnpm typecheck
	cd backend && uv run mypy src

lint:
	cd backend && uv run ruff check src tests ../scripts && uv run ruff format --check src tests ../scripts
	cd frontend && pnpm lint

test:
	cd frontend && pnpm test
	cd backend && uv run pytest

# Known vulnerabilities in what we install. Needs the internet, so it isn't part of check. CI runs both.
scan:
	python3 scripts/scan.py

check: typecheck lint test
