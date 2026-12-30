# social-media-agent

Multi-agent social media content creation and publishing platform built with **Google ADK**, **A2A (Agent-to-Agent) Protocol**, **MCP (Model Context Protocol)**, **Gemini**, and **Temporal**.

## Architecture

```mermaid
flowchart LR
    Hermes["Hermes Agent (Telegram)"] <-->|"Admin MCP"| Admin["Admin Control Plane"]
    Admin -->|"Signals / Triggers"| Temporal["Temporal Workflow (HITL + Retries)"]
    Temporal --> Orch["Orchestrator Agent (A2A)"]
    Orch <-->|"A2A"| Topic["Topic Picker Agent"]
    Orch <-->|"A2A"| Creator["Post Creator Agent"]
    Orch <-->|"A2A"| Social["Social Media Manager"]
    Topic -->|"Trends MCP"| Sources["HN / GitHub / RSS"]
    Social -->|"Twitter MCP"| X["X / Twitter (LinkedIn next)"]
```

- **Orchestrator Agent** (A2A Client) coordinates content discovery, drafting, and publishing.
- **Trending Topic Picker Agent** (A2A Server) discovers high-signal AI & software engineering topics via **Trends MCP** (`fetch_hackernews_top`, `fetch_github_trending`, `fetch_rss_feeds`).
- **Post Creator Agent** (A2A Server) drafts single posts tailored to `config/persona.yaml` with deterministic constraint validation.
- **Social Media Manager Agent** (A2A Server) publishes via **X/Twitter MCP** (`DRY_RUN` supported; extensible to LinkedIn MCP).
- **Temporal Workflows** (`ContentPipelineWorkflow`) manage durable scheduling, retries, and Human-in-the-Loop (HITL) approval waits.
- **Admin MCP Server** lets **Hermes Agent** (via Telegram) list pending drafts, approve/edit/reject posts, trigger runs, and check status.

See [tests/sample_tweets_output.md](tests/sample_tweets_output.md) for live dry-run output examples.

## Quickstart

```bash
cp .env.example .env
cp config/persona.example.yaml config/persona.yaml
uv sync

# Terminal 1: Start local Temporal dev server
make temporal-dev

# Terminal 2: Start all A2A agents + Temporal worker
make dev
```

## Visual Eval Dashboard (`adk web`) & CLI Evals

Google ADK includes a built-in web UI for inspecting agent trajectories, tool calls, and evaluation sets:

```bash
# Launch the ADK Web UI & Eval Dashboard
uv run adk web src/social_media_agent/agents

# Run CLI evaluation against evals/post_creator
uv run adk eval src/social_media_agent/agents/post_creator evals/post_creator/evalset.evalset.json --config_file_path evals/post_creator/test_config.json
```

## Hermes Agent Integration (Phone / Telegram)

Connect your **Hermes Agent** to the `admin-mcp` server over stdio:

```bash
uv run python -m social_media_agent.mcp_servers.admin_mcp
```

Set `HERMES_WEBHOOK_URL` (or `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`) in `.env` to receive draft notifications for approval.

## Testing

```bash
uv run pytest tests/
uv run ruff check .
uv run mypy src/
```

## Self-Hosting (Home Server)

```bash
docker compose up -d --build
```
Pair with **Cloudflare Tunnel** (`cloudflared`) or **Tailscale** so Hermes Agent can reach your home server securely without opening router ports.
