"""Temporal workflows for durable content generation, HITL review, and publishing."""

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from social_media_agent.workflows.activities import (
        draft_post_activity,
        notify_human_for_review_activity,
        pick_trending_topic_activity,
        publish_post_activity,
    )


@workflow.defn
class ContentPipelineWorkflow:
    """End-to-end workflow: Topic -> Draft -> Optional HITL Approval -> Publish."""

    def __init__(self) -> None:
        self._decision: dict[str, Any] | None = None

    @workflow.signal
    def human_decision(self, payload: dict[str, Any]) -> None:
        """Receive approve/reject/edit signal from Admin MCP / Hermes Agent."""
        self._decision = payload

    @workflow.run
    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        run_id: str = params["run_id"]
        topic_hint: str | None = params.get("topic_hint")
        require_review: bool = params.get("require_human_review", True)
        review_timeout_hours: int = params.get("review_timeout_hours", 24)

        retry = RetryPolicy(maximum_attempts=3, initial_interval=timedelta(seconds=5))

        topic = await workflow.execute_activity(
            pick_trending_topic_activity,
            topic_hint,
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=retry,
        )

        draft = await workflow.execute_activity(
            draft_post_activity,
            {"run_id": run_id, "topic": topic},
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=retry,
        )

        tweets: list[str] = draft["tweets"]

        if require_review:
            await workflow.execute_activity(
                notify_human_for_review_activity,
                draft,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=retry,
            )

            try:
                await workflow.wait_condition(
                    lambda: self._decision is not None,
                    timeout=timedelta(hours=review_timeout_hours),
                )
            except TimeoutError:
                return {"status": "timed_out", "draft_id": run_id}

            if not self._decision:
                return {"status": "timed_out", "draft_id": run_id}

            if not self._decision.get("approved", False):
                return {
                    "status": "rejected",
                    "draft_id": run_id,
                    "feedback": self._decision.get("feedback", ""),
                }

            if self._decision.get("edited_tweets"):
                tweets = self._decision["edited_tweets"]

        published = await workflow.execute_activity(
            publish_post_activity,
            {
                "draft_id": run_id,
                "tweets": tweets,
                "topic_title": topic.get("title", ""),
                "source_url": topic.get("source_url", ""),
            },
            start_to_close_timeout=timedelta(minutes=1),
            retry_policy=retry,
        )
        return {"status": "published", **published}
