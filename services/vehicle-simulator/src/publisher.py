"""Publisher port and adapters.

The simulator core depends only on the abstract Publisher. Concrete
adapters (stdout, MQTT, Modbus, etc.) are plugged in at startup.

This is the Ports & Adapters / Hexagonal Architecture pattern:
business logic doesn't know about transport.
"""

from abc import ABC, abstractmethod

import structlog

from .telemetry import TelemetryEvent

log = structlog.get_logger()


class Publisher(ABC):
    """The 'port' — anything that can receive telemetry events."""

    @abstractmethod
    async def publish(self, event: TelemetryEvent) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...


class StdoutPublisher(Publisher):
    """Adapter that logs telemetry as JSON to stdout.

    Used for Phase 1 development before MQTT is wired up. Also useful
    as a debug sink in production: bind a Docker log driver to it.
    """

    async def publish(self, event: TelemetryEvent) -> None:
        # model_dump_json is Pydantic's optimized JSON serializer.
        log.info(
            "telemetry",
            attraction=event.attraction_id,
            vehicle=event.vehicle_id,
            state=event.state.value,
            speed=round(event.speed_mps, 2),
            battery=round(event.battery_pct, 1),
            temp=round(event.temperature_c, 1),
            faults=[f.value for f in event.fault_codes] or None,
        )

    async def close(self) -> None:
        pass  # nothing to release
