"""Temporal workflow tests using time-skipping WorkflowEnvironment."""

from typing import Any

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from social_media_agent.workflows.content_workflow import ContentPipelineWorkflow

published_payloads: list[dict[str, Any]] = []


@activity.defn(name="pick_trending_topic_activity")
async def mock_pick_topic(topic_hint: str | None = None) -> dict[str, Any]:
    return {
        "topic_id": "t-1",
        "title": topic_hint or "Google ADK + A2A",
        "summary": "Multi-agent systems using A2A and MCP.",
        "source_name": "hackernews",
        "source_url": "https://news.ycombinator.com",
        "relevance_score": 9.0,
        "angle": "Why A2A matters for agent interoperability",
    }


@activity.defn(name="draft_post_activity")
async def mock_draft_post(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "draft_id": payload["run_id"],
        "topic_id": "t-1",
        "tweets": ["Building interoperable agents with Google ADK + A2A + MCP."],
    }


@activity.defn(name="notify_human_for_review_activity")
async def mock_notify(draft: dict[str, Any]) -> dict[str, Any]:
    return {"notified": True}


@activity.defn(name="publish_post_activity")
async def mock_publish(payload: dict[str, Any]) -> dict[str, Any]:
    published_payloads.append(payload)
    return {"draft_id": payload["draft_id"], "post_ids": ["dryrun_123"], "dry_run": True}


@pytest.mark.asyncio
async def test_workflow_approves_and_publishes_with_edits():
    published_payloads.clear()
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test-queue",
            workflows=[ContentPipelineWorkflow],
            activities=[mock_pick_topic, mock_draft_post, mock_notify, mock_publish],
        ):
            handle = await env.client.start_workflow(
                ContentPipelineWorkflow.run,
                args=[{"run_id": "run1", "require_human_review": True}],
                id="wf-approve-1",
                task_queue="test-queue",
            )
            await handle.signal(
                ContentPipelineWorkflow.human_decision,
                {"approved": True, "edited_tweets": ["Edited: ADK + A2A in production."]},
            )
            result = await handle.result()

    assert result["status"] == "published"
    assert published_payloads[0]["tweets"] == ["Edited: ADK + A2A in production."]


@pytest.mark.asyncio
async def test_workflow_rejects_without_publishing():
    published_payloads.clear()
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test-queue",
            workflows=[ContentPipelineWorkflow],
            activities=[mock_pick_topic, mock_draft_post, mock_notify, mock_publish],
        ):
            handle = await env.client.start_workflow(
                ContentPipelineWorkflow.run,
                args=[{"run_id": "run2", "require_human_review": True}],
                id="wf-reject-2",
                task_queue="test-queue",
            )
            await handle.signal(
                ContentPipelineWorkflow.human_decision,
                {"approved": False, "feedback": "Too generic"},
            )
            result = await handle.result()

    assert result["status"] == "rejected"
    assert len(published_payloads) == 0
