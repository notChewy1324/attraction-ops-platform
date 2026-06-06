"""Entrypoint: spin up a configurable fleet of vehicles."""

import asyncio
import logging
import signal
import sys

import structlog

from .publisher import StdoutPublisher
from .simulator import VehicleConfig, VehicleSimulator


def configure_logging() -> None:
    """Set up structlog to emit JSON-formatted logs to stdout."""
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=logging.INFO)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


async def main(num_vehicles: int = 3) -> None:
    configure_logging()
    log = structlog.get_logger()

    publisher = StdoutPublisher()
    simulators = [
        VehicleSimulator(
            config=VehicleConfig(
                attraction_id="space-mountain",
                vehicle_id=f"vehicle-{i+1:02d}",
                # Stagger the cycle times slightly so vehicles don't move in lockstep
                publish_interval_s=1.5 + (i * 0.1),
            ),
            publisher=publisher,
        )
        for i in range(num_vehicles)
    ]

    log.info("fleet_starting", count=num_vehicles)

    # Graceful shutdown on SIGINT / SIGTERM
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()

    def _signal_handler() -> None:
        log.info("shutdown_signal_received")
        for sim in simulators:
            sim.stop()
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    try:
        await asyncio.gather(*(sim.run() for sim in simulators))
    finally:
        await publisher.close()
        log.info("fleet_stopped")


if __name__ == "__main__":
    asyncio.run(main())
