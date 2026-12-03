"""The coordinator keeps the app-id registration warm only shortly after use."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from custom_components.cremalink_ha.const import KEEP_ALIVE_AFTER_ACTIVITY_SECONDS
from tests.helpers import FakeMonitorData, make_coordinator, make_device


def _setup(hass, status_name, **fields):
    calls = []
    device = make_device()
    device.keep_registration_alive = lambda: calls.append(1)
    coordinator = make_coordinator(hass, device)
    coordinator.data = FakeMonitorData(status_name=status_name, **fields)
    return coordinator, calls


async def test_keep_alive_runs_after_a_command(hass):
    coordinator, calls = _setup(hass, "ready")
    coordinator.note_activity()
    await coordinator._async_slow_lanes()
    assert calls == [1]


async def test_expect_reply_counts_as_activity(hass):
    coordinator, calls = _setup(hass, "ready")
    coordinator.expect_reply()
    await coordinator._async_slow_lanes()
    assert calls == [1]


async def test_no_keep_alive_without_a_command(hass):
    # Like the app (closed): an idle machine is left alone.
    coordinator, calls = _setup(hass, "ready")
    await coordinator._async_slow_lanes()
    assert calls == []


async def test_keep_alive_stops_after_the_window(hass):
    coordinator, calls = _setup(hass, "ready")
    coordinator.note_activity()
    later = coordinator._keep_alive_until + 1
    with patch(
        "custom_components.cremalink_ha.coordinator.time.monotonic",
        return_value=later,
    ):
        await coordinator._async_slow_lanes()
    assert calls == []


async def test_window_lasts_the_set_time(hass):
    coordinator, _ = _setup(hass, "ready")
    with patch(
        "custom_components.cremalink_ha.coordinator.time.monotonic",
        return_value=1000.0,
    ):
        coordinator.note_activity()
    assert coordinator._keep_alive_until == 1000.0 + KEEP_ALIVE_AFTER_ACTIVITY_SECONDS


async def test_keep_alive_skipped_in_standby(hass):
    # A sleeping machine lets the registration lapse anyway; waking re-registers.
    coordinator, calls = _setup(hass, "in_standby")
    coordinator.note_activity()
    await coordinator._async_slow_lanes()
    assert calls == []


async def test_keep_alive_skipped_while_not_reporting(hass):
    # An awake status older than auto-off + grace: the machine may long be off.
    old = datetime.now(UTC) - timedelta(hours=4)
    coordinator, calls = _setup(hass, "ready", received_at=old)
    coordinator.settings = {"auto_off": 3}
    coordinator.note_activity()
    assert coordinator.no_response
    await coordinator._async_slow_lanes()
    assert calls == []
