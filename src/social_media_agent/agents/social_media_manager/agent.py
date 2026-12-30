"""Social Media Manager A2A Agent (ADK + Gemini + Platform MCPs)."""

import sys

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

from social_media_agent.core.config import get_settings


def build_social_media_manager_agent() -> LlmAgent:
    settings = get_settings()

    twitter_mcp = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "social_media_agent.mcp_servers.twitter_mcp"],
            )
        )
    )

    instruction = """
You are the Social Media Manager Agent.
Your job is to publish approved posts to the target social platform using your MCP tools.
- For a single tweet, call `publish_tweet(text=...)`.
- For a multi-tweet thread, call `publish_thread(tweets=[...])`.
Always return the resulting `tweet_id`(s) and `dry_run` status.
""".strip()

    return LlmAgent(
        name="social_media_manager",
        model=settings.gemini_model_fast,
        description="Publishes approved social posts via platform MCP servers (X/Twitter, extensible to LinkedIn).",
        instruction=instruction,
        tools=[twitter_mcp],
    )


root_agent = build_social_media_manager_agent()
a2a_app = to_a2a(root_agent, port=8004)
