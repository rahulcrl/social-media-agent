"""Admin MCP Server for Hermes Agent (Telegram phone control & admin operations)."""

import uuid
from typing import Any

from mcp.server.mcpserver import MCPServer
from temporalio.client import Client

from social_media_agent.core.config import get_settings
from social_media_agent.core.db import (
    get_engine,
    get_session_factory,
    init_db,
    list_drafts_by_status,
    update_draft_status,
)
from social_media_agent.core.models import DraftStatus

mcp = MCPServer("admin-mcp")


async def _get_temporal_client() -> Client:
    settings = get_settings()
    return await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)


@mcp.tool()
async def list_pending_posts() -> list[dict[str, Any]]:
    """List all drafted posts currently awaiting human approval."""
    engine = get_engine()
    await init_db(engine)
    Session = get_session_factory(engine)
    async with Session() as session:
        drafts = await list_drafts_by_status(session, DraftStatus.PENDING_REVIEW)
    await engine.dispose()
    return [d.model_dump(mode="json") for d in drafts]


@mcp.tool()
async def approve_post(draft_id: str, edited_tweets: list[str] | None = None) -> dict[str, Any]:
    """Approve a pending post (optionally with edited text) and signal Temporal to publish."""
    engine = get_engine()
    await init_db(engine)
    Session = get_session_factory(engine)
    async with Session() as session:
        updated = await update_draft_status(
            session,
            draft_id=draft_id,
            status=DraftStatus.APPROVED,
            tweets=edited_tweets,
        )
    await engine.dispose()
    if updated is None:
        return {"ok": False, "error": f"Draft {draft_id} not found"}

    try:
        client = await _get_temporal_client()
        handle = client.get_workflow_handle(f"content-pipeline-{draft_id}")
        await handle.signal("human_decision", {"approved": True, "edited_tweets": edited_tweets})
    except Exception as exc:
        return {"ok": True, "db_updated": True, "temporal_signaled": False, "note": str(exc)}

    return {"ok": True, "db_updated": True, "temporal_signaled": True, "draft_id": draft_id}


@mcp.tool()
async def reject_post(draft_id: str, feedback: str = "") -> dict[str, Any]:
    """Reject a pending post and signal Temporal to cancel or revise."""
    engine = get_engine()
    await init_db(engine)
    Session = get_session_factory(engine)
    async with Session() as session:
        updated = await update_draft_status(session, draft_id=draft_id, status=DraftStatus.REJECTED)
    await engine.dispose()
    if updated is None:
        return {"ok": False, "error": f"Draft {draft_id} not found"}

    try:
        client = await _get_temporal_client()
        handle = client.get_workflow_handle(f"content-pipeline-{draft_id}")
        await handle.signal("human_decision", {"approved": False, "feedback": feedback})
    except Exception as exc:
        return {"ok": True, "db_updated": True, "temporal_signaled": False, "note": str(exc)}

    return {"ok": True, "db_updated": True, "temporal_signaled": True, "draft_id": draft_id}


@mcp.tool()
async def trigger_post_now(topic_hint: str | None = None) -> dict[str, Any]:
    """Start an on-demand ContentPipelineWorkflow run in Temporal."""
    settings = get_settings()
    run_id = uuid.uuid4().hex[:8]
    workflow_id = f"content-pipeline-{run_id}"
    client = await _get_temporal_client()
    await client.start_workflow(
        "ContentPipelineWorkflow",
        args=[{"run_id": run_id, "topic_hint": topic_hint}],
        id=workflow_id,
        task_queue=settings.temporal_task_queue,
    )
    return {"ok": True, "workflow_id": workflow_id, "run_id": run_id}


@mcp.tool()
async def get_system_status() -> dict[str, Any]:
    """Return runtime configuration and current draft queue summary."""
    settings = get_settings()
    engine = get_engine()
    await init_db(engine)
    Session = get_session_factory(engine)
    async with Session() as session:
        pending = await list_drafts_by_status(session, DraftStatus.PENDING_REVIEW)
        published = await list_drafts_by_status(session, DraftStatus.PUBLISHED)
    await engine.dispose()
    return {
        "dry_run": settings.dry_run,
        "require_human_review": settings.require_human_review,
        "posts_per_day": settings.posts_per_day,
        "pending_review_count": len(pending),
        "published_count": len(published),
    }


if __name__ == "__main__":
    mcp.run()
