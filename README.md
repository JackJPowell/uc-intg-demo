# Unfolded Circle Integration Demo

A demo repository for creating [Unfolded Circle Remote Two/3](https://www.unfoldedcircle.com/) integration drivers using the [ucapi-framework](https://github.com/jackjpowell/ucapi-framework).

## Getting Started

1. **Clone or use this demo** to create your own integration repository
2. **Rename the integration folder** from `intg-demo` to `intg-yourdevice`
3. **Update the following files** with your device-specific information:
   - `driver.json` - Integration metadata (name, description, developer info)
   - `intg-demo/const.py` - Device configuration and constants
   - `intg-demo/device.py` - Device communication logic
   - `intg-demo/media_player.py` - Media player entity implementation
   - `intg-demo/setup.py` - Setup flow and configuration forms
   - `intg-demo/discover.py` - Device discovery (if applicable)

## Project Structure

```
├── driver.json              # Integration metadata and configuration
├── intg-demo/           # Main integration code (rename this folder)
│   ├── const.py             # Constants and device configuration dataclass
│   ├── device.py            # Device communication and state management
│   ├── discover.py          # Network device discovery
│   ├── driver.py            # Main entry point
│   ├── media_player.py      # Media player entity
│   └── setup.py             # Setup flow and user configuration
├── config/                  # Runtime configuration storage
├── Dockerfile               # Container build configuration
├── pyproject.toml           # Runtime, development, and build dependencies
├── uv.lock                  # Locked dependency versions
└── .python-version          # Python version used by uv and CI
```

## Development

### Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/) (installs the Python version in `.python-version`, currently 3.14)
- Docker (optional, for containerized deployment)

### Local Development

1. Install runtime and development dependencies:
   ```bash
   uv sync
   ```

2. Run the integration:
   ```bash
   uv run python intg-demo/driver.py
   ```

Add runtime dependencies with `uv add your-device-library` and development tools
with `uv add --group test your-test-tool` (or the `lint`, `typing`, or `build`
group). The `dev` group includes all four groups; install everything with
`uv sync --group dev`. After dependency changes, run `uv lock` and commit both
`pyproject.toml` and `uv.lock`.

### Development checks

Run the hardware-independent test suite, lint and formatting checks, and type checker:

```bash
uv run --group test pytest
uv run --group lint ruff check .
uv run --group lint ruff format --check .
uv run --group typing ty check
```

Apply automatic lint fixes with `uv run --group lint ruff check . --fix`, then
format with `uv run --group lint ruff format .`. Ruff replaces pylint, flake8,
isort, and Black. Its rules and ty settings live in `pyproject.toml`.
See [code guidelines](docs/code_guidelines.md) for Python targets and typing details.
See [device lifecycle](docs/device_lifecycle.md) for framework contracts, simulated
power behavior, resource ownership, and shutdown policy.

Enable the repository's Git hooks once per clone:

```bash
bash setup.sh
```

The tag-push hook checks matching versions in the actual release commit's
`driver.json` and `pyproject.toml`. It does not require the project's version in
`uv.lock` to match. There is no lockfile commit hook.

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `UC_LOG_LEVEL` | Logging level (DEBUG, INFO, WARNING, ERROR) | `DEBUG` |
| `UC_CONFIG_HOME` | Configuration directory path | `/config` |
| `UC_INTEGRATION_INTERFACE` | Network interface to bind | `0.0.0.0` |
| `UC_INTEGRATION_HTTP_PORT` | HTTP port for the integration | `9090` |
| `UC_DISABLE_MDNS_PUBLISH` | Disable mDNS advertisement | `false` |

## Deployment

### Install on Remote

1. Build the integration package (tar.gz file)
2. Upload via the Remote's web configurator under Integrations
3. Configure your device through the setup wizard

### Release builds

Pushing a `v*` tag or manually running the Build & Release workflow builds the
AArch64 driver on an `ubuntu-22.04-arm` runner using Python from `.python-version`.
This runner uses glibc 2.35, providing an older build baseline for glibc 2.38 targets.
The build uses uv and the committed `uv.lock`:

```bash
uv run --no-dev --group build pyinstaller --clean --onedir --name intg-demo --collect-all zeroconf intg-demo/driver.py
```

Local builds target the machine's own architecture. After changing dependencies in
`pyproject.toml`, run `uv lock` and commit the updated lockfile. PyInstaller is in
the `build` dependency group. The workflow also publishes the Docker image and
creates the GitHub release.

Release, Docker, and local commands automatically refresh `uv.lock` when project
metadata changes, preferring existing dependency versions when compatible. No
lockfile guard scripts or extra validation jobs are required. Commit lockfile
updates made locally; updates during CI or Docker builds are not saved back to
the repository. Keeping the committed lockfile current helps separate builds use
the same dependency versions.

### Docker

Both Dockerfiles use Python 3.14 and resolve dependencies from `pyproject.toml`,
preferring compatible versions from `uv.lock`. The
development image includes the `dev` dependency group. Rebuild the image after
changing dependencies. When changing `.python-version`, update both Docker base
images to match.

Both images install dependencies at build time into `/opt/venv` and check runtime
imports with `/opt/venv/bin/python`. Startup and the development nodemon reload
command use this interpreter explicitly, so an older persisted `PATH` does not
select a Python environment without the dependencies.

When upgrading an existing deployment, remove any saved custom startup command
so the new image's default command takes effect, or replace it with
`/opt/venv/bin/python -u intg-demo/driver.py` (keeping any application arguments).
For Compose, remove a stale `command:` override or use:

```yaml
command: ["/opt/venv/bin/python", "-u", "intg-demo/driver.py"]
```

Recreate the container after updating its image and startup settings. Preserve
the existing configuration bind mount or named volume at `/config` when
recreating it; do not delete the configuration volume.

```bash
docker run -d \
  --name=uc-intg-yourdevice \
  --network host \
  -v $(pwd)/config:/config \
  --restart unless-stopped \
  ghcr.io/yourusername/uc-intg-yourdevice:latest
```

### Docker Compose

```yaml
services:
  uc-intg-yourdevice:
    image: ghcr.io/yourusername/uc-intg-yourdevice:latest
    container_name: uc-intg-yourdevice
    network_mode: host
    volumes:
      - ./config:/config
    restart: unless-stopped
```

## Customization Guide

### Adding Entity Types

The demo includes a Media Player entity. To add additional entity types:

1. Create a new entity file (e.g., `light.py`, `switch.py`, `climate.py`)
2. Import and add the entity class to `driver.py`:
   ```python
   driver = BaseIntegrationDriver(device_class=Device, entity_classes=[DeviceMediaPlayer, DeviceLight])
   ```

### Implementing Device Communication

Choose the framework base class that matches your device's communication model.
The demo uses `PollingDevice`; implement its hooks in `device.py`:

1. `establish_connection()` - Initialize all required state before returning; raise on failure.
2. `poll_device()` - Query state and publish updates at the configured interval.
3. Device-specific methods (power control, volume, etc.).

Inherit `connect()` and `disconnect()` so the framework coordinates startup,
polling, cancellation, and cleanup. `verify_connection()` belongs to
`StatelessHTTPDevice`, not this polling device. Other base classes have different
hooks and readiness contracts; see [device lifecycle](docs/device_lifecycle.md)
before adapting the example to a real transport.

### Customizing the Setup Flow

In `setup.py`, modify the `_MANUAL_INPUT_SCHEMA` to add fields for your device's configuration (IP, port, credentials, etc.).

## Resources

- [UC Integration Python Library](https://github.com/aitatoi/integration-python-library)
- [UCAPI Framework](https://github.com/jackjpowell/ucapi-framework)
- [Unfolded Circle Developer Documentation](https://github.com/unfoldedcircle/core-api)

## License

Mozilla Public License Version 2.0 - see [LICENSE](LICENSE) for details.
