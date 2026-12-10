"""Demo Integration Driver.

This is the main entry point for the demo integration driver. It initializes
the driver, sets up logging, and starts the integration API.

This demo integration serves as:
- A testing area for new developers learning the ucapi-framework
- A validation tool for testing framework changes
- An example of how to implement a complete integration

The demo device:
- Exposes a media_player entity
- Polls every 30 seconds and updates the media title with a random TV show
- Responds to PLAY_PAUSE by cycling to a new random TV show
- Requires no real hardware or network connectivity
"""

import asyncio

from ucapi_framework import BaseConfigManager, BaseIntegrationDriver, get_config_path

from const import DemoConfig
from device import DemoDevice
from media_player import DemoMediaPlayer
from remote import DemoRemote
from select_entity import DemoSelect
from setup import DemoSetupFlow


async def main() -> None:
    """Start the Demo integration driver."""
    BaseIntegrationDriver.configure_logging()

    # Initialize the integration driver with the demo device, media player, remote and select
    driver: BaseIntegrationDriver[DemoDevice, DemoConfig] = BaseIntegrationDriver(
        device_class=DemoDevice,
        entity_classes=[DemoMediaPlayer, DemoRemote, DemoSelect],
        command_buffering=True,
    )

    # Configure the device config manager with DemoConfig
    driver.config_manager = BaseConfigManager(
        get_config_path(driver.api.config_dir_path),
        driver.on_device_added,
        driver.on_device_removed,
        config_class=DemoConfig,
    )

    try:
        # Register all configured devices from config file
        await driver.register_all_device_instances()

        # Initialize the API with the driver configuration
        await driver.api.init("driver.json", DemoSetupFlow.create_handler(driver, discovery=None))

        # Keep the driver running
        await driver.run()
    finally:
        # Suspend pending connection/subscription work and await all device pollers.
        await driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
