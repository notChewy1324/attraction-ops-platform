"""Tests for the vehicle simulator state machine."""

import pytest

from src.publisher import Publisher
from src.simulator import VehicleConfig, VehicleSimulator
from src.telemetry import FaultCode, TelemetryEvent, VehicleState


class RecordingPublisher(Publisher):
    """Test double: records published events instead of transmitting them."""

    def __init__(self):
        self.events: list[TelemetryEvent] = []

    async def publish(self, event: TelemetryEvent) -> None:
        self.events.append(event)

    async def close(self) -> None:
        pass


@pytest.fixture
def config():
    # Fast cycle for tests
    return VehicleConfig(
        attraction_id="test-attraction",
        vehicle_id="test-vehicle",
        publish_interval_s=0.01,
        state_durations={
            VehicleState.STATION_STOP: 0.02,
            VehicleState.DISPATCHING: 0.02,
            VehicleState.ACCELERATING: 0.02,
            VehicleState.CRUISING: 0.02,
            VehicleState.BRAKING: 0.02,
        },
    )


async def test_simulator_starts_at_station(config):
    """A fresh vehicle should report STATION_STOP with speed 0."""
    pub = RecordingPublisher()
    sim = VehicleSimulator(config, pub)

    # Run for one tick, then stop.
    import asyncio
    task = asyncio.create_task(sim.run())
    await asyncio.sleep(0.005)
    sim.stop()
    await task

    assert pub.events, "expected at least one event"
    first = pub.events[0]
    assert first.state == VehicleState.STATION_STOP
    assert first.speed_mps == 0.0


async def test_simulator_progresses_through_states(config):
    """Over several cycles the vehicle should visit multiple states."""
    pub = RecordingPublisher()
    sim = VehicleSimulator(config, pub)

    import asyncio
    task = asyncio.create_task(sim.run())
    await asyncio.sleep(0.3)  # plenty of cycles given the fast config
    sim.stop()
    await task

    states_seen = {e.state for e in pub.events}
    # We should at minimum have left the station
    assert VehicleState.STATION_STOP in states_seen
    assert len(states_seen) > 1, f"expected multiple states, got {states_seen}"


async def test_estop_injection_halts_vehicle(config):
    """Injecting E-stop should transition to EMERGENCY_STOP and stay there."""
    pub = RecordingPublisher()
    sim = VehicleSimulator(config, pub)

    import asyncio
    task = asyncio.create_task(sim.run())
    await asyncio.sleep(0.05)
    sim.inject_fault(FaultCode.E_STOP_ENGAGED)
    await asyncio.sleep(0.1)
    sim.stop()
    await task

    # Last several events should all be EMERGENCY_STOP with speed=0
    final_events = pub.events[-3:]
    assert all(e.state == VehicleState.EMERGENCY_STOP for e in final_events)
    assert all(e.speed_mps == 0.0 for e in final_events)


async def test_clear_faults_recovers_from_estop(config):
    """clear_faults() is the only path out of EMERGENCY_STOP."""
    pub = RecordingPublisher()
    sim = VehicleSimulator(config, pub)

    import asyncio
    task = asyncio.create_task(sim.run())
    await asyncio.sleep(0.02)
    sim.inject_fault(FaultCode.E_STOP_ENGAGED)
    await asyncio.sleep(0.05)
    sim.clear_faults()
    await asyncio.sleep(0.05)
    sim.stop()
    await task

    # Should have recovered to STATION_STOP at some point
    states_after_clear = [e.state for e in pub.events]
    assert VehicleState.STATION_STOP in states_after_clear[-5:]
