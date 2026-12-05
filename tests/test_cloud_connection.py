"""The machine shows as offline while the cloud has lost its Wi-Fi module."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from custom_components.cremalink_ha import binary_sensor as binary_sensor_mod
from custom_components.cremalink_ha import coordinator as coordinator_mod
from custom_components.cremalink_ha import sensor as sensor_mod
from custom_components.cremalink_ha import switch as switch_mod
from custom_components.cremalink_ha.const import (
    CONNECTION_CHECK_SECONDS,
    NO_RESPONSE_STATUS,
    OFFLINE_STATUS,
)
from homeassistant.exceptions import HomeAssistantError

from tests.helpers import (
    FakeMonitorData,
    make_coordinator,
    make_device,
    make_entry,
    setup_entities,
)


def _cloud_entry():
    return make_entry(data={"connection_type": "cloud"})


def _ready():
    return FakeMonitorData(status_name="ready", received_at=datetime.now(UTC))


def _device(states, **overrides):
    """A device whose cloud connection reads the given states in turn."""
    calls = []

    def _cloud_online():
        calls.append(1)
        return states[min(len(calls), len(states)) - 1]

    device = make_device(**overrides)
    device.cloud_online = _cloud_online
    device.connection_calls = calls
    return device


async def _check(coordinator):
    coordinator._schedule_connection_check()
    if coordinator._connection_task is not None:
        await coordinator._connection_task


async def test_offline_is_read_at_most_once_a_minute(hass):
    device = _device([False, True])
    coordinator = make_coordinator(hass, device)
    coordinator.data = _ready()
    clock = [1000.0]
    with patch.object(coordinator_mod.time, "monotonic", lambda: clock[0]):
        await _check(coordinator)
        assert coordinator.offline
        await _check(coordinator)
        assert len(device.connection_calls) == 1  # not again within the minute
        clock[0] += CONNECTION_CHECK_SECONDS
        await _check(coordinator)
    assert len(device.connection_calls) == 2
    assert not coordinator.offline
    assert coordinator.cloud_online is True


async def test_checked_while_asleep(hass):
    # The Wi-Fi can drop in standby too, where the slow lanes are skipped.
    device = _device([False])
    standby = FakeMonitorData(status_name="in_standby", received_at=datetime.now(UTC))
    device.get_monitor = lambda: standby
    coordinator = make_coordinator(hass, device)
    coordinator._first_update_done = True
    coordinator.data = await coordinator._async_update_data()
    await coordinator._connection_task
    assert coordinator.offline


async def test_new_frame_ends_offline(hass):
    device = _device([False])
    coordinator = make_coordinator(hass, device)
    old = _ready()
    coordinator.data = old
    await _check(coordinator)
    assert coordinator.offline
    coordinator._end_offline_on_new_frame(old)
    assert coordinator.offline  # the same old frame proves nothing
    fresh = FakeMonitorData(status_name="in_standby", received_at=datetime.now(UTC))
    coordinator._end_offline_on_new_frame(fresh)
    assert not coordinator.offline


async def test_unknown_connection_is_not_offline(hass):
    # LAN or an older library: no connection state, nothing changes.
    coordinator = make_coordinator(hass, make_device())
    coordinator.data = _ready()
    await _check(coordinator)
    assert coordinator.cloud_online is None
    assert not coordinator.offline


async def test_no_keep_alive_while_offline(hass):
    calls = []
    device = _device([False])
    device.keep_registration_alive = lambda: calls.append(1)
    coordinator = make_coordinator(hass, device)
    coordinator.data = _ready()
    coordinator.note_activity()
    coordinator.cloud_online = False
    await coordinator._async_slow_lanes()
    assert calls == []


async def test_status_sensor_shows_offline_before_no_response(hass):
    device = _device([False])
    device.monitor_profile = type(
        "P", (), {"enums": {"status": {0: "in_standby", 7: "ready"}}}
    )()
    coordinator, entities = await setup_entities(
        hass, make_entry(), device, sensor_mod, _ready()
    )
    status = {e.unique_id: e for e in entities}["entry1_status_name"]
    assert OFFLINE_STATUS in status.options
    coordinator.cloud_online = False
    coordinator._unanswered = True  # both apply: offline is the clearer reason
    assert status.native_value == OFFLINE_STATUS
    coordinator.cloud_online = True
    assert status.native_value == NO_RESPONSE_STATUS


async def test_commands_are_refused_while_offline(hass):
    sent = []
    device = _device([False], do=lambda cmd: sent.append(cmd))
    coordinator, entities = await setup_entities(
        hass, make_entry(), device, switch_mod, _ready()
    )
    coordinator.cloud_online = False
    power = next(e for e in entities if e.unique_id == "entry1_power")
    assert power.is_on is None  # the reported state is old
    with pytest.raises(HomeAssistantError) as err:
        await power.async_turn_off()
    assert err.value.translation_key == "offline"
    assert sent == []


async def test_connection_sensor_follows_the_cloud(hass):
    device = _device([True])
    coordinator, entities = await setup_entities(
        hass, _cloud_entry(), device, binary_sensor_mod, _ready()
    )
    sensor = next(e for e in entities if e.unique_id == "entry1_cloud_connection")
    coordinator.cloud_online = None
    assert not sensor.available
    coordinator.cloud_online = False
    assert sensor.available and sensor.is_on is False
    coordinator.cloud_online = True
    assert sensor.is_on is True


async def test_no_connection_sensor_without_cloud_state(hass):
    _, entities = await setup_entities(
        hass, _cloud_entry(), make_device(), binary_sensor_mod, _ready()
    )
    assert "entry1_cloud_connection" not in {e.unique_id for e in entities}


async def test_no_connection_sensor_on_lan(hass):
    # LAN devices have the method too, but can never tell.
    _, entities = await setup_entities(
        hass, make_entry(), _device([None]), binary_sensor_mod, _ready()
    )
    assert "entry1_cloud_connection" not in {e.unique_id for e in entities}
