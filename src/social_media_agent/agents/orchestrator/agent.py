"""Orchestrator Agent coordinating Topic Picker, Post Creator, and Social Media Manager via A2A."""

from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

from social_media_agent.core.config import get_settings


def build_orchestrator_agent() -> LlmAgent:
    settings = get_settings()

    topic_picker = RemoteA2aAgent(
        name="trending_topic_picker",
        description="Finds trending AI and software engineering topics.",
        agent_card=f"{settings.topic_agent_url}{AGENT_CARD_WELL_KNOWN_PATH}",
    )
    post_creator = RemoteA2aAgent(
        name="post_creator",
        description="Drafts and validates X/Twitter posts and threads.",
        agent_card=f"{settings.creator_agent_url}{AGENT_CARD_WELL_KNOWN_PATH}",
    )
    social_manager = RemoteA2aAgent(
        name="social_media_manager",
        description="Publishes approved posts to X/Twitter.",
        agent_card=f"{settings.social_agent_url}{AGENT_CARD_WELL_KNOWN_PATH}",
    )

    instruction = """
You are the Orchestrator Agent for the Social Media Content Creation system.
Coordinate the sub-agents to:
1. Pick a high-signal trending topic using `trending_topic_picker`.
2. Draft a post or thread using `post_creator`.
3. Only publish via `social_media_manager` when explicitly instructed that human review is approved (or not required).
""".strip()

    return LlmAgent(
        name="orchestrator",
        model=settings.gemini_model_fast,
        description="Coordinates content discovery, drafting, and publishing across A2A agents.",
        instruction=instruction,
        sub_agents=[topic_picker, post_creator, social_manager],
    )


root_agent = build_orchestrator_agent()
a2a_app = to_a2a(root_agent, port=8000)
