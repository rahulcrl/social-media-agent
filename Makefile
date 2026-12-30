.PHONY: sync test lint typecheck dev temporal-dev

sync:
	uv sync

test:
	uv run pytest tests/

evals:
	uv run pytest evals/

lint:
	uv run ruff check .

typecheck:
	uv run mypy src/

temporal-dev:
	temporal server start-dev

dev:
	uv run python -m social_media_agent.launcher
