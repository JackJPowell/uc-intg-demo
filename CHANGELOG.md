# Integration Demo Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Fixed

- Use `/opt/venv/bin/python` for Docker startup and development reloads so saved
  PATH settings cannot select an environment without the integration dependencies.
  Verify runtime imports during both image builds and forward entrypoint arguments.

## v1.1.1 - 2026-03-11

### Fixed

- Corrected a bug where select entity would trigger connection timeouts

---

## v0.1.0 - 2025-12-03
### Added
- Initial demo release based on ucapi-framework.
- Media player entity demo with common features.
- Device communication demo with connection management.
- Setup flow with manual device entry.
- mDNS device discovery demo.
- Docker and Docker Compose configurations.
- Development environment with core-simulator.
