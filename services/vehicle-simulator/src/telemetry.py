"""Telemetry data model.

This module defines the *contract* between the simulator and any
consumer (HMI, alert engine, historian). Changes here are breaking
changes — bump the schema version and document in an ADR.
"""

from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, Field


SCHEMA_VERSION = "1.0.0"


class VehicleState(StrEnum):
    """Operational states of a ride vehicle.

    Modeled on real ride control system states. Order matters for
    UIs that render state progress.
    """
    STATION_STOP = "station_stop"
    DISPATCHING = "dispatching"
    ACCELERATING = "accelerating"
    CRUISING = "cruising"
    BRAKING = "braking"
    EMERGENCY_STOP = "emergency_stop"


class FaultCode(StrEnum):
    """Standardized fault codes.

    Real ICS fault codes are typically numeric (e.g. Modbus exception
    codes 0x01-0x0B). We use strings here for readability in a portfolio
    project; a future ADR may introduce a numeric mapping.
    """
    NONE = "OK"
    LOW_BATTERY = "F_BAT_LOW"
    BATTERY_CRITICAL = "F_BAT_CRIT"
    OVERHEAT = "F_TEMP_HIGH"
    OVERSPEED = "F_SPEED_OVER"
    SENSOR_FAILURE = "F_SENSOR"
    E_STOP_ENGAGED = "F_ESTOP"
    COMM_LOSS = "F_COMM"


class TelemetryEvent(BaseModel):
    """One sample of vehicle state.

    Published every ~1-2s by each vehicle. The JSON serialization of
    this model is the on-the-wire format — keep the field names stable.
    """
    schema_version: str = SCHEMA_VERSION
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp; never use local time in OT systems.",
    )
    attraction_id: str
    vehicle_id: str

    # Operational
    state: VehicleState
    zone: str = Field(description="Current track zone, e.g. 'station', 'lift-1', 'helix'")

    # Physical metrics
    speed_mps: float = Field(ge=0, description="Speed in meters per second")
    battery_pct: float = Field(ge=0, le=100, description="Battery state of charge")
    temperature_c: float = Field(description="Motor/battery compartment temperature in Celsius")

    # Faults
    fault_codes: list[FaultCode] = Field(default_factory=list)

    @property
    def is_faulted(self) -> bool:
        """Convenience: any non-OK fault present?"""
        return any(fc != FaultCode.NONE for fc in self.fault_codes)
