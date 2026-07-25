"""Assembly Service entrypoint."""

from __future__ import annotations

import asyncio
import signal

from oryn_assembly.config import get_settings
from oryn_assembly.consumers import AssemblyConsumer
from oryn_platform.logging import configure_logging, get_logger


async def _run() -> None:
    settings = get_settings()
    log = get_logger("main")
    log.info("Starting assembly service")

    # Import storage lazily so settings override works in tests
    from oryn_assembly.storage import build_storage_backend

    storage = build_storage_backend(settings)

    consumer = AssemblyConsumer(settings, storage)

    stop_event = asyncio.Event()

    def _signal_handler(*_):
        log.info("Shutdown signal received")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    run_task = asyncio.create_task(consumer.run())
    stop_task = asyncio.create_task(stop_event.wait())

    await asyncio.wait({run_task, stop_task}, return_when=asyncio.FIRST_COMPLETED)
    await consumer.stop()
    log.info("Assembly service stopped")


def main() -> None:
    settings = get_settings()
    configure_logging("assembly", level=settings.log_level)
    asyncio.run(_run())


if __name__ == "__main__":
    main()
