"""Trending Topic Picker A2A Agent (ADK + Gemini + Trends MCP)."""

import sys

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

from social_media_agent.core.config import get_settings, load_persona


def build_topic_picker_agent() -> LlmAgent:
    settings = get_settings()
    persona = load_persona(settings)
    topics_str = ", ".join(persona.topics) or "AI engineering, software engineering, personal learning"
    rss_feeds = persona.sources.get("rss_feeds", [])
    languages = persona.sources.get("github_trending_languages", ["python"])
    hn_min_score = persona.sources.get("hackernews_min_score", 80)

    trends_mcp = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "social_media_agent.mcp_servers.trends_mcp"],
            )
        )
    )

    instruction = f"""
You are the Trending Topic Picker Agent for {persona.name} ({persona.handle}).
Your job is to find 1-3 high-signal, timely topics in: {topics_str}.

Use your Trends MCP tools to gather fresh developer & AI discussions:
- `fetch_hackernews_top(min_score={hn_min_score})`
- `fetch_github_trending(language=...)` for languages: {languages}
- `fetch_rss_feeds(feed_urls={rss_feeds})`
Select the single best topic that offers a concrete technical insight or engineering lesson.
Return a structured JSON object matching TopicCandidate:
{{
  "topic_id": "short-slug",
  "title": "...",
  "summary": "...",
  "source_name": "...",
  "source_url": "...",
  "relevance_score": 8.5,
  "angle": "Why this matters for builders"
}}
""".strip()

    return LlmAgent(
        name="trending_topic_picker",
        model=settings.gemini_model_fast,
        description="Discovers high-signal trending topics in AI and software engineering.",
        instruction=instruction,
        tools=[trends_mcp],
    )


root_agent = build_topic_picker_agent()
a2a_app = to_a2a(root_agent, port=8001)
