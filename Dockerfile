FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY config/ ./config/

RUN uv sync --no-dev

CMD ["uv", "run", "python", "-m", "social_media_agent.launcher"]
