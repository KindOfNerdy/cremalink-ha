"""The machine counts as not reporting when a command brings no new frame."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from custom_components.cremalink_ha import coordinator as coordinator_mod
from custom_components.cremalink_ha import sensor as sensor_mod
from custom_components.cremalink_ha.const import (
    NO_RESPONSE_STATUS,
    REPLY_TIMEOUT_SECONDS,
)

from tests.helpers import (
    FakeMonitorData,
    make_coordinator,
    make_device,
    make_entry,
    setup_entities,
)


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


async def _cycle(coordinator, monitor):
    coordinator.device.get_monitor = lambda: monitor
    coordinator.data = await coordinator._async_update_data()


def _fresh(**fields):
    """A monitor whose frame is recent (the awake-too-long check stays quiet)."""
    fields.setdefault("status_name", "ready")
    return FakeMonitorData(**fields)


async def _watched(hass, frame):
    monitor = _fresh(received_at=frame)
    coordinator = make_coordinator(hass, make_device(), monitor)
    coordinator.data = monitor
    coordinator.expect_reply()
    return coordinator, monitor


async def test_unanswered_command_marks_no_response(hass):
    clock = _Clock()
    frame = datetime.now(UTC)
    with patch.object(coordinator_mod.time, "monotonic", clock):
        coordinator, monitor = await _watched(hass, frame)
        await _cycle(coordinator, monitor)
        assert not coordinator.no_response  # still within the deadline
        clock.now += REPLY_TIMEOUT_SECONDS
        await _cycle(coordinator, monitor)
        assert coordinator.no_response


async def test_new_frame_in_time_clears_the_watch(hass):
    clock = _Clock()
    frame = datetime.now(UTC)
    with patch.object(coordinator_mod.time, "monotonic", clock):
        coordinator, _ = await _watched(hass, frame)
        await _cycle(coordinator, _fresh(received_at=frame + timedelta(seconds=30)))
        clock.now += REPLY_TIMEOUT_SECONDS
        await _cycle(coordinator, _fresh(received_at=frame + timedelta(seconds=30)))
        assert not coordinator.no_response


async def test_next_frame_ends_no_response(hass):
    clock = _Clock()
    frame = datetime.now(UTC)
    with patch.object(coordinator_mod.time, "monotonic", clock):
        coordinator, monitor = await _watched(hass, frame)
        clock.now += REPLY_TIMEOUT_SECONDS
        await _cycle(coordinator, monitor)
        assert coordinator.no_response
        await _cycle(coordinator, _fresh(received_at=frame + timedelta(minutes=5)))
        assert not coordinator.no_response


async def test_awake_longer_than_auto_off_is_no_response(hass):
    coordinator = make_coordinator(hass, make_device())
    coordinator.settings = {"auto_off": 0}  # 15 min
    old = datetime.now(UTC) - timedelta(minutes=21)
    coordinator.data = FakeMonitorData(status_name="ready", received_at=old)
    assert coordinator.no_response
    coordinator.settings = {"auto_off": 3}  # 3 h
    assert not coordinator.no_response


async def test_old_frame_while_asleep_is_fine(hass):
    coordinator = make_coordinator(hass, make_device())
    old = datetime.now(UTC) - timedelta(days=2)
    coordinator.data = FakeMonitorData(status_name="in_standby", received_at=old)
    assert not coordinator.no_response


async def test_status_sensor_shows_no_response(hass):
    entry = make_entry()
    device = make_device()
    device.monitor_profile = type(
        "P", (), {"enums": {"status": {0: "in_standby", 7: "ready"}}}
    )()
    old = datetime.now(UTC) - timedelta(hours=5)
    monitor = FakeMonitorData(status_name="ready", received_at=old)
    _, entities = await setup_entities(hass, entry, device, sensor_mod, monitor)
    status = {e.unique_id: e for e in entities}["entry1_status_name"]
    assert NO_RESPONSE_STATUS in status.options
    assert status.native_value == NO_RESPONSE_STATUS


async def _power(hass, status_name):
    from custom_components.cremalink_ha import switch as switch_mod

    device = make_device(do=lambda _cmd: None)
    monitor = FakeMonitorData(status_name=status_name, received_at=datetime.now(UTC))
    coordinator, entities = await setup_entities(
        hass, make_entry(), device, switch_mod, monitor=monitor
    )
    power = next(e for e in entities if e.unique_id == "entry1_power")
    return coordinator, power


async def test_power_on_while_asleep_waits_for_a_reply(hass):
    coordinator, power = await _power(hass, "in_standby")
    await power.async_turn_on()
    assert coordinator._reply_watch is not None


async def test_power_off_while_asleep_expects_nothing(hass):
    # Off while already off produces no frame and must not count as silence.
    coordinator, power = await _power(hass, "in_standby")
    await power.async_turn_off()
    assert coordinator._reply_watch is None


async def test_power_switch_is_unknown_while_not_answering(hass):
    coordinator, power = await _power(hass, "ready")
    coordinator._unanswered = True
    assert power.is_on is None


# --- warnings that newer data proves outdated ---------------------------------


class _Stats:
    def __init__(self, level, updated):
        self.cloud_counters = {"grounds_container_percentage": level}
        self.data_updated_at = updated


def _coordinator_with(hass, *, level, counted_after_frame):
    frame = datetime.now(UTC) - timedelta(hours=2)
    coordinator = make_coordinator(hass, make_device())
    coordinator.data = FakeMonitorData(
        status_name="ready", received_at=frame, is_waste_container_full=True
    )
    delta = timedelta(minutes=30 if counted_after_frame else -30)
    coordinator.statistics = _Stats(level, (frame + delta).timestamp())
    return coordinator


async def test_emptied_grounds_container_resolves_the_flag(hass):
    coordinator = _coordinator_with(hass, level=0, counted_after_frame=True)
    assert coordinator.resolved_flags == {"is_waste_container_full"}


async def test_full_level_keeps_the_flag(hass):
    coordinator = _coordinator_with(hass, level=93, counted_after_frame=True)
    assert coordinator.resolved_flags == frozenset()


async def test_level_older_than_the_frame_proves_nothing(hass):
    coordinator = _coordinator_with(hass, level=0, counted_after_frame=False)
    assert coordinator.resolved_flags == frozenset()


async def test_grounds_sensor_turns_off_once_emptied(hass):
    from custom_components.cremalink_ha import binary_sensor as binary_sensor_mod

    frame = datetime.now(UTC) - timedelta(hours=2)
    monitor = FakeMonitorData(
        status_name="ready", received_at=frame, is_waste_container_full=True
    )
    coordinator, entities = await setup_entities(
        hass, make_entry(), make_device(), binary_sensor_mod, monitor=monitor
    )
    full = next(e for e in entities if e.unique_id == "entry1_is_waste_container_full")
    assert full.is_on is True
    coordinator.statistics = _Stats(0, (frame + timedelta(minutes=30)).timestamp())
    assert full.is_on is False


async def test_resolved_flag_does_not_block_a_drink(hass):
    from custom_components.cremalink_ha.brewing import brew_problems

    coordinator = _coordinator_with(hass, level=0, counted_after_frame=True)
    assert brew_problems(coordinator.data, {}) != []
    assert brew_problems(coordinator.data, {}, coordinator.resolved_flags) == []


async def test_unreachable_machine_gets_its_own_message(hass):
    from homeassistant.exceptions import HomeAssistantError

    def fail(_cmd):
        raise ConnectionError("Could not set app_id, so cannot send command.")

    from custom_components.cremalink_ha import switch as switch_mod

    device = make_device(do=fail)
    monitor = FakeMonitorData(status_name="in_standby")
    _, entities = await setup_entities(
        hass, make_entry(), device, switch_mod, monitor=monitor
    )
    power = next(e for e in entities if e.unique_id == "entry1_power")
    try:
        await power.async_turn_on()
    except HomeAssistantError as err:
        assert err.translation_key == "unreachable"
    else:
        raise AssertionError("expected HomeAssistantError")


async def test_awake_within_auto_off_and_grace_is_fine(hass):
    coordinator = make_coordinator(hass, make_device())
    coordinator.settings = {"auto_off": 0}  # 15 min
    recent = datetime.now(UTC) - timedelta(minutes=19)
    coordinator.data = FakeMonitorData(status_name="ready", received_at=recent)
    assert not coordinator.no_response
