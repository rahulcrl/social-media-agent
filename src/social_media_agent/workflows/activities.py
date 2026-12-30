"""Temporal activities bridging workflows to ADK agents, DB, and Hermes/Telegram notifications."""

import json
import uuid
from typing import Any

import httpx
import structlog
from google.adk.runners import InMemoryRunner
from google.genai import types
from temporalio import activity

from social_media_agent.agents.post_creator.agent import root_agent as post_creator_agent
from social_media_agent.agents.social_media_manager.agent import root_agent as social_manager_agent
from social_media_agent.agents.trending_topic_picker.agent import root_agent as topic_picker_agent
from social_media_agent.core.config import get_settings
from social_media_agent.core.db import (
    get_engine,
    get_session_factory,
    init_db,
    mark_topic_seen,
    save_draft,
    update_draft_status,
)
from social_media_agent.core.models import DraftStatus, Platform, PostDraft
from social_media_agent.mcp_servers.twitter_mcp import publish_thread, publish_tweet

logger = structlog.get_logger(__name__)


async def _run_adk_agent(agent: Any, prompt: str) -> str:
    """Run an ADK agent in-process with automatic model fallback on rate/quota errors."""
    settings = get_settings()
    candidates = [agent.model, *[m for m in settings.fallback_models if m != agent.model]]
    last_exc: Exception | None = None

    for model_id in candidates:
        try:
            active_agent = agent if model_id == agent.model else agent.model_copy(update={"model": model_id})
            runner = InMemoryRunner(agent=active_agent, app_name="social-media-agent")
            session = await runner.session_service.create_session(
                app_name="social-media-agent", user_id="workflow"
            )
            content = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
            final_text = ""
            async for event in runner.run_async(
                user_id="workflow", session_id=session.id, new_message=content
            ):
                if event.is_final_response() and event.content and event.content.parts:
                    final_text = "".join(p.text or "" for p in event.content.parts)
            return final_text
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "adk_agent_model_failed_trying_fallback",
                agent=agent.name,
                model=model_id,
                error=str(exc),
            )

    raise RuntimeError(f"All models failed for agent {agent.name}: {last_exc}") from last_exc


@activity.defn
async def pick_trending_topic_activity(topic_hint: str | None = None) -> dict[str, Any]:
    """Ask Trending Topic Picker Agent to select a fresh topic."""
    prompt = "Find the best trending AI or software engineering topic right now."
    if topic_hint:
        prompt += f" Focus on this hint if relevant: {topic_hint}"
    raw = await _run_adk_agent(topic_picker_agent, prompt)
    try:
        # Extract JSON block if wrapped in markdown fences
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(cleaned)
    except Exception:
        return {
            "topic_id": f"topic-{uuid.uuid4().hex[:6]}",
            "title": topic_hint or "Agentic AI Systems in Production",
            "summary": raw[:500],
            "source_name": "agent_synthesis",
            "source_url": "",
            "relevance_score": 8.0,
            "angle": "Practical engineering takeaways",
        }


@activity.defn
async def draft_post_activity(payload: dict[str, Any]) -> dict[str, Any]:
    """Ask Post Creator Agent to draft a post and persist it in the DB."""
    topic = payload["topic"]
    run_id = payload["run_id"]
    feedback = payload.get("feedback")

    prompt = f"Draft an X/Twitter post for this topic:\n{json.dumps(topic, indent=2)}"
    if feedback:
        prompt += f"\n\nIncorporate this human feedback:\n{feedback}"

    raw = await _run_adk_agent(post_creator_agent, prompt)
    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        parsed = json.loads(cleaned)
        tweets = parsed.get("tweets") or [raw[:275]]
        rationale = parsed.get("rationale", "")
    except Exception:
        tweets = [raw.strip()[:275] or "Exploring multi-agent systems with Google ADK, A2A, and MCP."]
        rationale = "Fallback formatting"

    settings = get_settings()
    status = DraftStatus.PENDING_REVIEW if settings.require_human_review else DraftStatus.APPROVED
    draft = PostDraft(
        draft_id=run_id,
        topic_id=topic.get("topic_id", run_id),
        platform=Platform.X_TWITTER,
        tweets=tweets,
        rationale=rationale,
        status=status,
    )

    engine = get_engine()
    await init_db(engine)
    Session = get_session_factory(engine)
    async with Session() as session:
        await save_draft(session, draft)
    await engine.dispose()

    return draft.model_dump(mode="json")


@activity.defn
async def notify_human_for_review_activity(draft: dict[str, Any]) -> dict[str, Any]:
    """Send draft to Hermes Agent webhook or Telegram Bot API for phone review."""
    settings = get_settings()
    message = (
        f"New X/Twitter draft ready for review (draft_id: {draft['draft_id']}):\n\n"
        + "\n---\n".join(draft["tweets"])
        + "\n\nReply via Hermes to approve, edit, or reject."
    )

    if settings.hermes_webhook_url:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(settings.hermes_webhook_url, json={"draft": draft, "message": message})
            return {"notified": True, "channel": "hermes_webhook", "status_code": resp.status_code}

    if settings.telegram_bot_token and settings.telegram_chat_id:
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json={"chat_id": settings.telegram_chat_id, "text": message})
            return {"notified": True, "channel": "telegram", "status_code": resp.status_code}

    logger.info("human_review_notification_local", draft_id=draft["draft_id"], message=message)
    return {"notified": False, "channel": "log_only", "message": message}


@activity.defn
async def publish_post_activity(payload: dict[str, Any]) -> dict[str, Any]:
    """Publish approved post (DRY_RUN aware) and record completion in DB."""
    draft_id = payload["draft_id"]
    tweets: list[str] = payload["tweets"]
    topic_title = payload.get("topic_title", "")
    source_url = payload.get("source_url", "")

    if len(tweets) == 1:
        res = publish_tweet(tweets[0])
        post_ids = [res["tweet_id"]]
    else:
        res = publish_thread(tweets)
        post_ids = res["tweet_ids"]

    engine = get_engine()
    await init_db(engine)
    Session = get_session_factory(engine)
    async with Session() as session:
        await update_draft_status(
            session,
            draft_id=draft_id,
            status=DraftStatus.PUBLISHED,
            tweets=tweets,
            external_post_ids=post_ids,
        )
        if topic_title:
            await mark_topic_seen(session, title=topic_title, source_url=source_url)
    await engine.dispose()

    return {"draft_id": draft_id, "post_ids": post_ids, "dry_run": res["dry_run"], "agent": social_manager_agent.name}
