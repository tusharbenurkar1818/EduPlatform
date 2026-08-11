"""Background worker: consumes evaluation jobs from the Redis queue.

Runs as a separate long-lived process (see docker-compose.yml). Pops jobs
from the `evaluation_queue` Redis list, simulates processing, and updates
the corresponding Evaluation row through QUEUED -> PROCESSING -> COMPLETED.
"""
import asyncio
import json
import signal

import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import AsyncSessionLocal
from app.repositories.evaluation_repo import EvaluationRepository

settings = get_settings()
configure_logging(debug=settings.debug)
logger = get_logger("evaluation_worker")

DUMMY_RESULT = "Evaluation completed successfully."
_shutdown = False


def _handle_shutdown(signum, frame) -> None:
    global _shutdown
    logger.info("Received shutdown signal, finishing current job then exiting...")
    _shutdown = True


async def process_job(raw_job: str) -> None:
    job = json.loads(raw_job)
    evaluation_id = job["evaluation_id"]
    session_id = job.get("session_id")
    logger.info("Processing evaluation %s (session %s)", evaluation_id, session_id)

    async with AsyncSessionLocal() as db:
        repo = EvaluationRepository(db)
        evaluation = await repo.get_by_id(evaluation_id)
        if not evaluation:
            logger.warning("Evaluation %s not found, skipping", evaluation_id)
            return

        await repo.mark_processing(evaluation)
        logger.info("Evaluation %s -> PROCESSING", evaluation_id)

        # Simulate processing time (e.g. an LLM/grading call).
        await asyncio.sleep(3)

        await repo.mark_completed(evaluation, DUMMY_RESULT)
        logger.info("Evaluation %s -> COMPLETED", evaluation_id)


async def run_worker() -> None:
    redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
    logger.info("Evaluation worker started, listening on '%s'", settings.evaluation_queue_name)

    while not _shutdown:
        try:
            # BRPOP blocks up to 5s waiting for a job, then loops so we can
            # check the shutdown flag periodically.
            result = await redis_client.brpop(settings.evaluation_queue_name, timeout=5)
            if result is None:
                continue
            _, raw_job = result
            await process_job(raw_job)
        except Exception:
            logger.exception("Error while processing job")
            await asyncio.sleep(1)

    await redis_client.aclose()
    logger.info("Evaluation worker stopped")


def main() -> None:
    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
