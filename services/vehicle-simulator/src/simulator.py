"""Vehicle simulator core.

Each VehicleSimulator instance represents one ride vehicle and runs
its own state machine asynchronously. Many can run concurrently
in the same process via asyncio.

Telemetry is coherent with state — speed, battery drain, and
temperature all derive from the current state and time-in-state.
This makes the output look like a real ride, not a random number
generator.
"""

import asyncio
import random
from dataclasses import dataclass, field

import structlog

from .publisher import Publisher
from .telemetry import FaultCode, TelemetryEvent, VehicleState

log = structlog.get_logger()


# Zones around the track, in order of travel.
# In a real system these would come from the ride's track model.
TRACK_ZONES = ["station", "lift-1", "drop-1", "helix", "brake-run", "station"]


@dataclass
class VehicleConfig:
    attraction_id: str
    vehicle_id: str
    publish_interval_s: float = 1.5
    # How long to stay in each state before transitioning (seconds).
    # Real rides have ride-specific cycle times; we abstract.
    state_durations: dict[VehicleState, float] = field(
        default_factory=lambda: {
            VehicleState.STATION_STOP: 20.0,
            VehicleState.DISPATCHING: 3.0,
            VehicleState.ACCELERATING: 4.0,
            VehicleState.CRUISING: 30.0,
            VehicleState.BRAKING: 4.0,
            # EMERGENCY_STOP has no duration — needs operator reset.
        }
    )
    max_speed_mps: float = 25.0  # ~56 mph, typical for a coaster
    battery_drain_per_s: dict[VehicleState, float] = field(
        default_factory=lambda: {
            VehicleState.STATION_STOP: 0.005,
            VehicleState.DISPATCHING: 0.01,
            VehicleState.ACCELERATING: 0.08,
            VehicleState.CRUISING: 0.05,
            VehicleState.BRAKING: 0.02,
            VehicleState.EMERGENCY_STOP: 0.005,
        }
    )


class VehicleSimulator:
    """Simulates one ride vehicle.

    Lifecycle:
        sim = VehicleSimulator(config, publisher)
        await sim.run()  # runs until stop() is called or task is cancelled
    """

    # Normal forward state progression.
    _NORMAL_PROGRESSION = {
        VehicleState.STATION_STOP: VehicleState.DISPATCHING,
        VehicleState.DISPATCHING: VehicleState.ACCELERATING,
        VehicleState.ACCELERATING: VehicleState.CRUISING,
        VehicleState.CRUISING: VehicleState.BRAKING,
        VehicleState.BRAKING: VehicleState.STATION_STOP,
    }

    def __init__(self, config: VehicleConfig, publisher: Publisher):
        self.config = config
        self.publisher = publisher

        # Mutable state — encapsulated, not exposed.
        self._state = VehicleState.STATION_STOP
        self._zone_idx = 0
        self._state_entered_at: float = 0.0
        self._battery_pct: float = 100.0
        self._temperature_c: float = 22.0  # ambient
        self._injected_faults: set[FaultCode] = set()
        self._stop_event = asyncio.Event()

        self._log = log.bind(
            attraction=config.attraction_id,
            vehicle=config.vehicle_id,
        )

    # --- Public control surface ---

    def stop(self) -> None:
        """Request the run loop to exit gracefully."""
        self._stop_event.set()

    def inject_fault(self, fault: FaultCode) -> None:
        """Inject a fault for testing/demo purposes.

        In Phase 4 we'll wire this to an MQTT command topic so an
        operator can trigger faults from the HMI — invaluable for
        demoing the alert pipeline.
        """
        self._injected_faults.add(fault)
        self._log.warning("fault_injected", fault=fault.value)
        if fault == FaultCode.E_STOP_ENGAGED:
            self._transition_to(VehicleState.EMERGENCY_STOP)

    def clear_faults(self) -> None:
        """Operator-initiated reset. The only path out of E-stop."""
        self._injected_faults.clear()
        if self._state == VehicleState.EMERGENCY_STOP:
            self._transition_to(VehicleState.STATION_STOP)
        self._log.info("faults_cleared")

    # --- Main loop ---

    async def run(self) -> None:
        """Run until stop() or cancellation."""
        loop = asyncio.get_running_loop()
        self._state_entered_at = loop.time()
        self._log.info("simulator_started", initial_state=self._state.value)

        try:
            while not self._stop_event.is_set():
                self._tick(loop.time())
                event = self._build_event()
                await self.publisher.publish(event)

                # Sleep until next tick OR stop signal, whichever comes first.
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.config.publish_interval_s,
                    )
                except asyncio.TimeoutError:
                    pass  # normal — time for next tick
        finally:
            self._log.info("simulator_stopped")

    # --- State machine internals ---

    def _tick(self, now: float) -> None:
        """Advance state and update derived metrics."""
        elapsed = now - self._state_entered_at

        # Battery drain
        drain_rate = self.config.battery_drain_per_s.get(self._state, 0.01)
        self._battery_pct = max(0.0, self._battery_pct - drain_rate * self.config.publish_interval_s)

        # Temperature dynamics: rises with motion, decays toward ambient at rest.
        if self._state in (VehicleState.ACCELERATING, VehicleState.CRUISING):
            self._temperature_c += random.uniform(0.1, 0.4)
        else:
            # Newton's law of cooling, roughly
            self._temperature_c -= (self._temperature_c - 22.0) * 0.05

        # Auto-trigger faults from physical conditions
        if self._battery_pct < 5.0:
            self._injected_faults.add(FaultCode.BATTERY_CRITICAL)
        elif self._battery_pct < 15.0:
            self._injected_faults.add(FaultCode.LOW_BATTERY)

        if self._temperature_c > 75.0:
            self._injected_faults.add(FaultCode.OVERHEAT)

        # State transition?
        if self._state == VehicleState.EMERGENCY_STOP:
            return  # only operator reset gets us out

        duration = self.config.state_durations.get(self._state, 5.0)
        if elapsed >= duration:
            next_state = self._NORMAL_PROGRESSION[self._state]
            self._transition_to(next_state)

            # Advance zone when leaving the station
            if next_state == VehicleState.DISPATCHING:
                self._zone_idx = (self._zone_idx + 1) % len(TRACK_ZONES)
            elif next_state == VehicleState.STATION_STOP:
                self._zone_idx = 0  # back at station

    def _transition_to(self, new_state: VehicleState) -> None:
        loop = asyncio.get_running_loop()
        self._log.info(
            "state_transition",
            from_state=self._state.value,
            to_state=new_state.value,
        )
        self._state = new_state
        self._state_entered_at = loop.time()

    def _current_speed(self) -> float:
        """Derive speed from state and time-in-state."""
        loop = asyncio.get_running_loop()
        elapsed = loop.time() - self._state_entered_at
        duration = self.config.state_durations.get(self._state, 5.0)
        progress = min(1.0, elapsed / duration) if duration > 0 else 1.0

        match self._state:
            case VehicleState.STATION_STOP | VehicleState.DISPATCHING:
                return 0.0
            case VehicleState.EMERGENCY_STOP:
                return 0.0
            case VehicleState.ACCELERATING:
                # Linear ramp 0 -> max with a bit of noise
                return progress * self.config.max_speed_mps + random.uniform(-0.5, 0.5)
            case VehicleState.CRUISING:
                # Near max with noise
                return self.config.max_speed_mps + random.uniform(-1.5, 1.0)
            case VehicleState.BRAKING:
                return (1 - progress) * self.config.max_speed_mps + random.uniform(-0.3, 0.3)

    def _build_event(self) -> TelemetryEvent:
        faults = list(self._injected_faults) if self._injected_faults else [FaultCode.NONE]
        return TelemetryEvent(
            attraction_id=self.config.attraction_id,
            vehicle_id=self.config.vehicle_id,
            state=self._state,
            zone=TRACK_ZONES[self._zone_idx],
            speed_mps=max(0.0, self._current_speed()),
            battery_pct=self._battery_pct,
            temperature_c=self._temperature_c,
            fault_codes=faults,
        )
