# Architecture

## Reference model: the Purdue Enterprise Reference Architecture

Industrial control systems are organized into hierarchical layers,
formalized by ISA-95 and commonly referred to as the Purdue Model.
This project simulates Levels 1–3:

- **Level 0** — Physical process. Not simulated; conceptually the ride track and vehicle hardware.
- **Level 1** — Basic control. Simulated by the `vehicle-simulator` service: each instance plays the role of a PLC reading sensors and reporting state.
- **Level 2** — Area supervisory control. The MQTT broker (Mosquitto) acts as the data bus for an attraction "cell."
- **Level 3** — Site operations. Node-RED HMI for operators; alert engine; historian (via Prometheus).
- **Level 3.5** — DMZ. Reverse proxy + data diode pattern between OT and IT (added in Phase 7).
- **Level 4/5** — Enterprise/business. Out of scope; conceptually where ticketing, scheduling, and corporate IT would live.

## Why this layering matters

In OT systems, the security priority order inverts from IT:
**Safety → Availability → Integrity → Confidentiality**.
Each layer is isolated so that a compromise or fault at a higher
layer cannot propagate down to the physical process.

## Standards we explicitly reference

- **ISA-95** — Enterprise/control system integration (Purdue model).
- **ISA/IEC 62443** — Security for industrial automation and control systems.
- **NIST SP 800-82** — Guide to OT security.

## Architectural decisions

See [docs/adr/](adr/) for the ADR log.
