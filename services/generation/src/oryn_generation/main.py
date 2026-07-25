"""
Generation Service entrypoint.

Usage:
    python -m oryn_generation.main --queue script
    python -m oryn_generation.main --queue image
    python -m oryn_generation.main --queue voice
    python -m oryn_generation.main --queue score
    python -m oryn_generation.main --queue video
    python -m oryn_generation.main --queue outbox-relay
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys

from oryn_generation.config import get_settings
from oryn_platform.logging import configure_logging, get_logger

VALID_QUEUES = ("script", "image", "voice", "score", "video", "outbox-relay")


async def _run_worker(queue: str) -> None:
    settings = get_settings()
    log = get_logger("main")

    log.info("Starting generation worker", queue=queue, env=settings.oryn_env)

    if queue == "script":
        from oryn_generation.workers.script import ScriptWorker
        worker = ScriptWorker(settings)
    elif queue == "image":
        from oryn_generation.workers.image import ImageWorker
        worker = ImageWorker(settings)
    elif queue == "voice":
        from oryn_generation.workers.voice import VoiceWorker
        worker = VoiceWorker(settings)
    elif queue == "score":
        from oryn_generation.workers.score import ScoreWorker
        worker = ScoreWorker(settings)
    elif queue == "video":
        from oryn_generation.workers.video import VideoWorker
        worker = VideoWorker(settings)
    elif queue == "outbox-relay":
        from oryn_generation.workers.outbox import run_outbox_relay
        await run_outbox_relay(settings)
        return
    else:
        raise ValueError(f"Unknown queue: {queue}")

    stop_event = asyncio.Event()

    def _handle_signal(*_):
        log.info("Shutdown signal received", queue=queue)
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _handle_signal)

    run_task = asyncio.create_task(worker.run())
    stop_task = asyncio.create_task(stop_event.wait())

    done, pending = await asyncio.wait(
        {run_task, stop_task},
        return_when=asyncio.FIRST_COMPLETED,
    )
    for task in pending:
        task.cancel()
    await worker.stop()
    log.info("Worker stopped", queue=queue)


def main() -> None:
    parser = argparse.ArgumentParser(description="Oryn Generation Service worker")
    parser.add_argument(
        "--queue",
        choices=VALID_QUEUES,
        required=True,
        help="Which modality queue to consume",
    )
    args = parser.parse_args()

    settings = get_settings()
    configure_logging("generation-" + args.queue, level=settings.log_level)

    asyncio.run(_run_worker(args.queue))


if __name__ == "__main__":
    main()
