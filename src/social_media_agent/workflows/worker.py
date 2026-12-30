"""Temporal worker process hosting ContentPipelineWorkflow and its activities."""

import asyncio

import structlog
from temporalio.client import Client
from temporalio.worker import Worker

from social_media_agent.core.config import get_settings
from social_media_agent.workflows.activities import (
    draft_post_activity,
    notify_human_for_review_activity,
    pick_trending_topic_activity,
    publish_post_activity,
)
from social_media_agent.workflows.content_workflow import ContentPipelineWorkflow

logger = structlog.get_logger(__name__)


async def run_worker() -> None:
    settings = get_settings()
    client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
    logger.info(
        "starting_temporal_worker",
        address=settings.temporal_address,
        task_queue=settings.temporal_task_queue,
    )
    worker = Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[ContentPipelineWorkflow],
        activities=[
            pick_trending_topic_activity,
            draft_post_activity,
            notify_human_for_review_activity,
            publish_post_activity,
        ],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(run_worker())
