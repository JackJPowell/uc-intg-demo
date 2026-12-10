"""Exercise the installed framework lifecycle with the simulated device."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from ucapi import EntityTypes, Events, media_player
from ucapi_framework import BaseIntegrationDriver, DeviceEvents, create_entity_id

import driver as entrypoint
from const import TV_SHOWS, DemoConfig
from device import DemoDevice
from media_player import DemoMediaPlayer
from remote import DemoRemote
from select_entity import DemoSelect


@pytest.fixture
def lifecycle():
    loop = asyncio.new_event_loop()
    device = DemoDevice(DemoConfig("demo_test", "Test Demo", "192.0.2.1"), loop)
    yield device, loop

    async def cleanup():
        await device.disconnect()
        pending = asyncio.all_tasks() - {asyncio.current_task()}
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

    try:
        loop.run_until_complete(cleanup())
    finally:
        loop.close()


@pytest.mark.parametrize("command", ["power_on", "play_pause", "select_first_show"])
def test_direct_commands_initialize_attributes_without_starting_polling(lifecycle, command):
    device, loop = lifecycle
    loop.run_until_complete(getattr(device, command)())
    attrs = device.get_media_player_attributes(device.identifier)
    assert attrs.MEDIA_TITLE == device.media_title in TV_SHOWS
    assert attrs.MEDIA_IMAGE_URL
    assert not device.is_connected


def test_shared_connect_readiness_power_off_and_reconnect(lifecycle, monkeypatch):
    device, loop = lifecycle

    async def scenario():
        started, release, polling = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original = device.establish_connection

        async def initialize():
            started.set()
            await release.wait()
            await original()

        async def poll():
            polling.set()
            await asyncio.Future()

        initialize_mock = AsyncMock(side_effect=initialize)
        monkeypatch.setattr(device, "establish_connection", initialize_mock)
        monkeypatch.setattr(device, "poll_device", AsyncMock(side_effect=poll))
        ready = []

        def connected(identifier):
            ready.append((identifier, device.is_connected, device.state, device.media_title))
            assert device.get_media_player_attributes(identifier).MEDIA_TITLE == device.media_title

        device.events.on(DeviceEvents.CONNECTED, connected)
        first = asyncio.create_task(device.connect())
        await started.wait()
        assert not device.is_connected
        assert not ready
        second = asyncio.create_task(device.connect())
        release.set()
        assert await asyncio.gather(first, second) == [True, True]
        await polling.wait()
        assert initialize_mock.await_count == device.poll_device.await_count == 1
        assert ready == [(device.identifier, True, media_player.States.ON, device.media_title)]
        worker = device._poll_task
        assert await device.connect()
        assert device._poll_task is worker
        await device.power_off()
        assert device.state == media_player.States.OFF
        assert device.is_connected  # Simulated power is independent of polling health.
        await asyncio.gather(device.disconnect(), device.disconnect())
        assert worker.done()
        assert not device.is_connected
        assert device.state == media_player.States.OFF
        assert await device.connect()
        assert initialize_mock.await_count == 2
        assert device._poll_task is not worker
        assert device.state == media_player.States.ON

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


def test_startup_failure_is_not_readiness_and_can_retry(lifecycle, monkeypatch):
    device, loop = lifecycle
    original = device.establish_connection
    errors, connected = Mock(), Mock()
    device.events.on(DeviceEvents.ERROR, errors)
    device.events.on(DeviceEvents.CONNECTED, connected)
    monkeypatch.setattr(device, "establish_connection", AsyncMock(side_effect=ConnectionError("startup failed")))
    assert loop.run_until_complete(device.connect()) is False
    assert not device.is_connected
    assert device._poll_task is None
    connected.assert_not_called()
    errors.assert_called_once_with(device.identifier, "startup failed")
    monkeypatch.setattr(device, "establish_connection", original)
    assert loop.run_until_complete(device.connect()) is True
    connected.assert_called_once_with(device.identifier)


@pytest.mark.parametrize("interrupt", ["cancel", "disconnect"])
def test_interrupted_startup_propagates_cancellation_and_can_retry(lifecycle, monkeypatch, interrupt):
    device, loop = lifecycle

    async def scenario():
        started, finished = asyncio.Event(), asyncio.Event()
        original = device.establish_connection

        async def initialize():
            started.set()
            try:
                await asyncio.Future()
            finally:
                finished.set()

        monkeypatch.setattr(device, "establish_connection", initialize)
        connected = Mock()
        device.events.on(DeviceEvents.CONNECTED, connected)
        connecting = asyncio.create_task(device.connect())
        await started.wait()
        if interrupt == "cancel":
            connecting.cancel()
        else:
            await device.disconnect()
        with pytest.raises(asyncio.CancelledError):
            await connecting
        assert finished.is_set()
        assert not device.is_connected
        assert device._poll_task is None
        connected.assert_not_called()
        monkeypatch.setattr(device, "establish_connection", original)
        assert await device.connect()

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


def test_reconnect_waits_for_cleanup_even_if_disconnect_caller_is_cancelled(lifecycle, monkeypatch):
    device, loop = lifecycle

    async def scenario():
        polling, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def poll():
            polling.set()
            try:
                await asyncio.Future()
            finally:
                cleaning.set()
                await release.wait()

        monkeypatch.setattr(device, "poll_device", poll)
        initialize = AsyncMock(wraps=device.establish_connection)
        monkeypatch.setattr(device, "establish_connection", initialize)
        assert await device.connect()
        await polling.wait()
        worker = device._poll_task
        disconnecting = asyncio.create_task(device.disconnect())
        await cleaning.wait()
        disconnecting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await disconnecting
        attempted = asyncio.Event()

        async def reconnect():
            attempted.set()
            return await device.connect()

        reconnecting = asyncio.create_task(reconnect())
        await attempted.wait()
        assert not reconnecting.done()
        assert initialize.await_count == 1
        release.set()
        assert await reconnecting
        assert worker.done()
        assert initialize.await_count == 2

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


def test_ended_poll_worker_is_unhealthy_and_explicit_connect_restarts_it(lifecycle, monkeypatch):
    device, loop = lifecycle

    async def scenario():
        monkeypatch.setattr(device, "poll_device", AsyncMock(side_effect=asyncio.CancelledError))
        assert await device.connect()
        worker = device._poll_task
        await worker
        assert not device.is_connected
        monkeypatch.setattr(device, "poll_device", AsyncMock())
        assert await device.connect()
        assert device.is_connected
        assert device._poll_task is not worker

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


def test_failed_poll_retries_without_reinitialization(lifecycle, monkeypatch):
    device, loop = lifecycle

    async def scenario():
        retried = asyncio.Event()
        calls = 0

        async def poll():
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ConnectionError("simulated request failure")
            retried.set()
            await asyncio.Future()

        # Retry immediately in this test; completion is synchronized by an event.
        monkeypatch.setattr(device, "_poll_interval", 0)
        monkeypatch.setattr(device, "poll_device", poll)
        initialize = AsyncMock(wraps=device.establish_connection)
        monkeypatch.setattr(device, "establish_connection", initialize)
        assert await device.connect()
        worker = device._poll_task
        await retried.wait()
        assert calls == 2
        assert device.is_connected
        assert device._poll_task is worker
        initialize.assert_awaited_once()

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


@pytest.mark.parametrize(
    "suspend,resume",
    [
        ("on_r2_enter_standby", "on_r2_exit_standby"),
        ("on_r2_disconnect_cmd", "on_r2_connect_cmd"),
    ],
)
def test_driver_preserves_definitions_and_pending_subscriptions(lifecycle, monkeypatch, suspend, resume):
    _, loop = lifecycle

    async def scenario():
        driver = BaseIntegrationDriver(
            DemoDevice, [DemoMediaPlayer, DemoRemote, DemoSelect], loop=loop, command_buffering=True
        )
        monkeypatch.setattr(driver.api, "set_device_state", AsyncMock())
        config = DemoConfig("driver_test", "Driver Test", "192.0.2.2")
        driver.add_configured_device(config, connect=False)
        entity_id = create_entity_id(EntityTypes.MEDIA_PLAYER, config.identifier)
        entity = driver.api.available_entities.get(entity_id)
        device = entity._device
        ready = asyncio.Event()
        device.events.on(DeviceEvents.CONNECTED, lambda *_: ready.set())
        try:
            await getattr(driver, suspend)()
            await driver.on_subscribe_entities([entity_id])
            assert not device.is_connected
            assert driver.api.configured_entities.get(entity_id) is None
            # Wake and subscribe overlap; both must use the same initialization.
            initialize = AsyncMock(wraps=device.establish_connection)
            monkeypatch.setattr(device, "establish_connection", initialize)
            await getattr(driver, resume)()
            await driver.on_subscribe_entities([entity_id])
            await ready.wait()
            await device.events.wait_for_complete()
            assert initialize.await_count == 1
            assert driver.api.configured_entities.get(entity_id) is entity
            await driver.refresh_entity_state(entity_id)
            assert entity.attributes[media_player.Attributes.STATE] == media_player.States.ON
            assert entity.attributes[media_player.Attributes.MEDIA_TITLE] in TV_SHOWS
            await getattr(driver, suspend)()
            await device.events.wait_for_complete()
            assert not device.is_connected
            assert driver.api.available_entities.get(entity_id) is entity
            assert entity.attributes[media_player.Attributes.STATE] == media_player.States.UNAVAILABLE
            ready.clear()
            await getattr(driver, resume)()
            await ready.wait()
            await device.events.wait_for_complete()
            assert initialize.await_count == 2
            assert driver.api.configured_entities.get(entity_id) is entity
        finally:
            await driver.on_r2_disconnect_cmd()
            await device.events.wait_for_complete()

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


@pytest.mark.parametrize("withdraw", ["unsubscribe", "client_disconnect", "remove"])
def test_withdrawn_subscription_is_not_replayed_on_wake(lifecycle, monkeypatch, withdraw):
    _, loop = lifecycle

    async def scenario():
        driver = BaseIntegrationDriver(DemoDevice, [DemoMediaPlayer, DemoRemote, DemoSelect], loop=loop)
        monkeypatch.setattr(driver.api, "set_device_state", AsyncMock())
        config = DemoConfig("withdraw_test", "Withdraw Test", "192.0.2.3")
        driver.add_configured_device(config, connect=False)
        entity_id = create_entity_id(EntityTypes.MEDIA_PLAYER, config.identifier)
        device = driver.api.available_entities.get(entity_id)._device
        client = object()
        try:
            await driver.on_r2_enter_standby()
            # Exercise the actual client-scoped handlers registered with ucapi.
            driver.api._events.emit(Events.SUBSCRIBE_ENTITIES, [entity_id], websocket=client)
            await driver.api._events.wait_for_complete()
            if withdraw == "unsubscribe":
                driver.api._events.emit(Events.UNSUBSCRIBE_ENTITIES, [entity_id], websocket=client)
            elif withdraw == "client_disconnect":
                driver.api._events.emit(Events.CLIENT_DISCONNECTED, websocket=client)
            else:
                driver.remove_device(config.identifier)
            await driver.api._events.wait_for_complete()
            await driver.on_r2_exit_standby()
            # The default wake connects remaining devices even without subscribers.
            if withdraw != "remove":
                assert await device.connect()
                await device.events.wait_for_complete()
            assert driver.api.configured_entities.get(entity_id) is None
            if withdraw == "remove":
                assert driver.api.available_entities.get(entity_id) is None
                await device.disconnect()
                assert not device.is_connected
        finally:
            await driver.on_r2_disconnect_cmd()
            await device.events.wait_for_complete()

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


def test_removing_connected_device_stops_its_poller(lifecycle, monkeypatch):
    _, loop = lifecycle

    async def scenario():
        driver = BaseIntegrationDriver(DemoDevice, DemoMediaPlayer, loop=loop)
        monkeypatch.setattr(driver.api, "set_device_state", AsyncMock())
        config = DemoConfig("remove_test", "Remove Test", "192.0.2.4")
        driver.add_configured_device(config, connect=False)
        entity_id = create_entity_id(EntityTypes.MEDIA_PLAYER, config.identifier)
        device = driver.api.available_entities.get(entity_id)._device
        assert await device.connect()
        await device.events.wait_for_complete()
        stopped = asyncio.Event()
        original = device.disconnect

        async def disconnect():
            await original()
            stopped.set()

        monkeypatch.setattr(device, "disconnect", disconnect)
        worker = device._poll_task
        driver.remove_device(config.identifier)
        await stopped.wait()
        assert worker.done()
        assert not device.is_connected
        assert driver.api.available_entities.get(entity_id) is None
        await driver.on_r2_disconnect_cmd()

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))


@pytest.mark.parametrize("exit_mode", ["cancel", "return", "register_failure", "init_failure", "run_failure"])
def test_entrypoint_runs_driver_and_awaits_shutdown_on_exit(lifecycle, monkeypatch, exit_mode):
    _, loop = lifecycle

    async def scenario():
        started, cleaned = asyncio.Event(), asyncio.Event()
        driver = Mock(spec=BaseIntegrationDriver)
        driver.register_all_device_instances = AsyncMock()
        driver.api = Mock()
        driver.api.init = AsyncMock()

        async def run():
            driver.register_all_device_instances.assert_awaited_once()
            driver.api.init.assert_awaited_once()
            started.set()
            if exit_mode == "cancel":
                await asyncio.Future()
            elif exit_mode == "run_failure":
                raise RuntimeError("run failed")

        async def shutdown():
            cleaned.set()

        driver.run = AsyncMock(side_effect=run)
        driver.shutdown = AsyncMock(side_effect=shutdown)
        if exit_mode == "register_failure":
            driver.register_all_device_instances.side_effect = RuntimeError("registration failed")
        elif exit_mode == "init_failure":
            driver.api.init.side_effect = RuntimeError("API initialization failed")
        monkeypatch.setattr(entrypoint, "BaseIntegrationDriver", Mock(return_value=driver))
        monkeypatch.setattr(entrypoint, "BaseConfigManager", Mock())
        monkeypatch.setattr(entrypoint, "get_config_path", Mock(return_value="unused"))
        monkeypatch.setattr(entrypoint.DemoSetupFlow, "create_handler", Mock())
        running = asyncio.create_task(entrypoint.main())
        if exit_mode == "cancel":
            await started.wait()
            running.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running
        elif exit_mode == "return":
            await running
        else:
            message = {
                "register_failure": "registration failed",
                "init_failure": "API initialization failed",
                "run_failure": "run failed",
            }[exit_mode]
            with pytest.raises(RuntimeError, match=message):
                await running
        assert cleaned.is_set()
        driver.shutdown.assert_awaited_once()
        driver.on_r2_disconnect_cmd.assert_not_called()
        if exit_mode in {"register_failure", "init_failure"}:
            driver.run.assert_not_awaited()
        else:
            driver.run.assert_awaited_once()
        if exit_mode == "register_failure":
            driver.api.init.assert_not_awaited()

    loop.run_until_complete(asyncio.wait_for(scenario(), 2))
