"""Hardware-independent checks for the demo's device, entities, and library."""

import asyncio
from unittest.mock import Mock

import pytest
from ucapi import BrowseOptions, Paging, SearchOptions, StatusCodes, media_player
from ucapi.select import Commands

import browser
from const import TV_SHOWS, DemoConfig
from device import DemoDevice
from media_player import DemoMediaPlayer
from select_entity import DemoSelect


@pytest.fixture
def demo():
    loop = asyncio.new_event_loop()
    device = DemoDevice(DemoConfig("demo_test", "Test Demo", "192.0.2.1"), loop)
    # Observe update notifications without scheduling entity callbacks or polling.
    device.push_update = Mock()
    yield device, loop
    loop.close()


def test_connection_and_power_updates(demo):
    device, loop = demo
    assert device.state == media_player.States.OFF
    loop.run_until_complete(device.establish_connection())
    assert device.state == media_player.States.ON
    assert device.media_title in TV_SHOWS
    attrs = device.get_media_player_attributes(device.identifier)
    assert attrs.MEDIA_TITLE == device.media_title

    loop.run_until_complete(device.power_toggle())
    assert device.state == media_player.States.OFF
    assert device.media_title == attrs.MEDIA_TITLE == ""
    loop.run_until_complete(device.power_toggle())
    assert device.state == media_player.States.ON
    assert attrs.MEDIA_TITLE == device.media_title in TV_SHOWS
    assert device.push_update.call_count == 3


def test_poll_changes_show_only_while_on(demo):
    device, loop = demo
    loop.run_until_complete(device.poll_device())
    device.push_update.assert_not_called()
    loop.run_until_complete(device.establish_connection())
    previous = device.media_title
    loop.run_until_complete(device.poll_device())
    assert device.media_title in TV_SHOWS
    assert device.media_title != previous
    assert device.get_media_player_attributes(device.identifier).MEDIA_TITLE == device.media_title


def test_play_pause_from_off_and_resume(demo):
    device, loop = demo
    loop.run_until_complete(device.play_pause())
    assert device.state == media_player.States.PLAYING
    assert device.media_title in TV_SHOWS
    loop.run_until_complete(device.play_pause())
    assert device.state == media_player.States.PAUSED
    previous = device.media_title
    loop.run_until_complete(device.play_pause())
    assert device.state == media_player.States.PLAYING
    assert device.media_title != previous


def test_show_navigation_wraps_and_powers_on(demo):
    device, loop = demo
    loop.run_until_complete(device.select_first_show())
    assert device.media_title == TV_SHOWS[0]
    assert device.state == media_player.States.ON
    loop.run_until_complete(device.select_previous_show())
    assert device.media_title == TV_SHOWS[-1]
    loop.run_until_complete(device.select_next_show())
    assert device.media_title == TV_SHOWS[0]
    loop.run_until_complete(device.select_last_show())
    assert device.media_title == TV_SHOWS[-1]


def test_select_rejects_invalid_options(demo):
    device, loop = demo
    entity = DemoSelect(device.device_config, device)
    for params in (None, {}, {"option": "Unknown show"}):
        result = loop.run_until_complete(entity.select_cmd_handler(entity, Commands.SELECT_OPTION, params))
        assert result == StatusCodes.BAD_REQUEST
    assert device.state == media_player.States.OFF
    result = loop.run_until_complete(entity.select_cmd_handler(entity, Commands.SELECT_OPTION, {"option": TV_SHOWS[0]}))
    assert result == StatusCodes.OK
    assert device.media_title == TV_SHOWS[0]


def test_media_player_commands(demo):
    device, loop = demo
    entity = DemoMediaPlayer(device.device_config, device)
    assert loop.run_until_complete(entity.handle_command(entity, media_player.Commands.PLAY_MEDIA, {})) == (
        StatusCodes.BAD_REQUEST
    )
    assert loop.run_until_complete(entity.handle_command(entity, "unsupported", None)) == StatusCodes.NOT_IMPLEMENTED
    result = loop.run_until_complete(
        entity.handle_command(entity, media_player.Commands.PLAY_MEDIA, {"media_id": TV_SHOWS[-1]})
    )
    assert result == StatusCodes.OK
    assert device.media_title == TV_SHOWS[-1]


def test_browse_root_and_paginated_shows():
    root = browser.browse(BrowseOptions())
    assert root.media.media_id == "root"
    assert root.media.items[0].media_id == "tv_shows"
    result = browser.browse(BrowseOptions(media_id="tv_shows", paging=Paging(page=2, limit=3)))
    assert [item.title for item in result.media.items] == TV_SHOWS[3:6]
    assert result.pagination.page == 2
    assert result.pagination.limit == 3
    assert result.pagination.count == len(TV_SHOWS)


def test_browse_known_and_unknown_show():
    result = browser.browse(BrowseOptions(media_id=TV_SHOWS[0]))
    assert result.media.can_play
    assert result.media.media_id == TV_SHOWS[0]
    missing = browser.browse(BrowseOptions(media_id="unknown"))
    assert missing.media is None
    assert missing.pagination.count == 0


def test_search_is_case_insensitive_and_paginates():
    result = browser.search(SearchOptions(query="  THE  ", paging=Paging(page=2, limit=2)))
    expected = [title for title in TV_SHOWS if "the" in title.lower()]
    assert [item.title for item in result.media] == expected[2:4]
    assert result.pagination.count == len(expected)
    assert all(item.can_play for item in result.media)


@pytest.mark.parametrize("query, expected", [("", TV_SHOWS), ("no matching title", [])])
def test_search_empty_and_missing(query, expected):
    result = browser.search(SearchOptions(query=query, paging=Paging(limit=100)))
    assert [item.title for item in result.media] == expected
    assert result.pagination.count == len(expected)
