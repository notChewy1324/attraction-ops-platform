# Attraction Ops Platform

A simulated theme park attraction operations platform modeling industrial
control system (ICS) patterns: telemetry from field-level devices,
supervisory monitoring, alerting, and observability — built to the
Purdue Enterprise Reference Architecture.

> Inspired by the engineering behind real ride operations centers
> (Disney's Technical Infrastructure & Digital Imagineering teams,
> Universal's UCSF, et al.). Not affiliated with any of them.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

> Coming in Phase 5 (containerization).
> Until then, see per-service READMEs under `services/`.

## Project status

| Phase | Status |
|---|---|
| 0. Repo scaffolding | ☐ |
| 1. Vehicle telemetry simulator | ☐ |
| 2. MQTT transport | ☐ |
| 3. Node-RED HMI | ☐ |
| 4. Alert engine | ☐ |
| 5. Docker Compose + Purdue segmentation | ☐ |
| 6. Prometheus + Grafana | ☐ |
| 7. OT hardening (mTLS, ACLs, 62443) | ☐ |
| 8. Documentation & runbooks | ☐ |
| 9. Industrial protocols (Modbus, OPC-UA) | ☐ |

## License

MIT — see [LICENSE](LICENSE).
