"""Binary sensor platform for the Cremalink integration."""

from cremalink.ecam.monitor_bits import ALARM_BITS, SWITCH_BITS
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .brewing import excluded_bits
from .const import (
    CONF_CONNECTION_TYPE,
    CONNECTION_CLOUD,
    DOMAIN,
    STANDBY_STATUSES,
    device_info,
)
from .coordinator import CremalinkCoordinator
from .registry import migrate_unique_ids, remove_entities

#: Monitor predicates: (key, icon, device class). Names come from the entity
#: translations, keyed by ``key``.
BINARY_SENSORS = [
    ("is_busy", None, BinarySensorDeviceClass.RUNNING),
    ("is_idle", "mdi:sleep", None),
    ("is_watertank_open", "mdi:water-boiler-alert", BinarySensorDeviceClass.DOOR),
    ("is_watertank_empty", "mdi:water-off", BinarySensorDeviceClass.PROBLEM),
    ("is_waste_container_full", "mdi:delete-alert", BinarySensorDeviceClass.PROBLEM),
    (
        "is_waste_container_missing",
        "mdi:delete-alert",
        BinarySensorDeviceClass.PROBLEM,
    ),
]

#: BINARY_SENSORS keys that stay in the normal entity section; anything
#: else (Idle, every switch/alarm bit sensor) is diagnostic.
_PRIMARY_BINARY_KEYS = {
    "is_busy",
    "is_watertank_open",
    "is_watertank_empty",
    "is_waste_container_full",
    "is_waste_container_missing",
}

#: Earlier keys of switch bits; the registry entries keep their entity ids.
_RENAMED_SWITCH_BITS = {
    "milk_carafe_hot": "milk_carafe_present",
    "milk_carafe_cold": "milk_carafe_cold_present",
}


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the binary sensor platform.

    Args:
        hass: The Home Assistant instance.
        entry: The config entry.
        async_add_entities: Function to add entities.
    """
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]

    entities = []
    for key, icon, dev_class in BINARY_SENSORS:
        entities.append(CremalinkBinarySensor(coordinator, entry, key, icon, dev_class))

    # Every other documented monitor bit: motor position, clean knob, doors,
    # hardware faults… Rare faults are registered but disabled by default.
    # The device map may narrow the documented bits to what the model has:
    # ``exclude`` bits are not created (stale registry entries are removed),
    # ``disabled_by_default`` bits are registered disabled, and
    # ``switch_names`` gives bits their meaning on this model (Eletta: the
    # milk carafes instead of a chocolate tank).
    policy = getattr(coordinator.device, "monitor_bits", None) or {}
    switch_table = getattr(coordinator.device, "switch_bits", None) or SWITCH_BITS
    excluded = set(excluded_bits(coordinator.device))
    disabled = set(policy.get("disabled_by_default") or ())
    # A model with a cold carafe of its own: the documented bit is the hot one.
    two_carafes = any(
        bit.key == "milk_carafe_cold_present" for bit in switch_table.values()
    )
    for bit in switch_table.values():
        if bit.key in excluded:
            continue
        entities.append(
            CremalinkBitSensor(
                coordinator,
                entry,
                "switch",
                bit,
                "mdi:toggle-switch-outline",
                None,
                enabled_default=bit.common and bit.key not in disabled,
                translation_key="switch_milk_carafe_hot"
                if two_carafes and bit.key == "milk_carafe_present"
                else None,
            )
        )
    for bit in ALARM_BITS.values():
        if bit.key in excluded:
            continue
        entities.append(
            CremalinkBitSensor(
                coordinator,
                entry,
                "alarm",
                bit,
                "mdi:alert-outline",
                BinarySensorDeviceClass.PROBLEM,
                enabled_default=bit.common and bit.key not in disabled,
            )
        )

    # The Wi-Fi module's cloud connection, where the library can read it.
    if entry.data.get(CONF_CONNECTION_TYPE) == CONNECTION_CLOUD and callable(
        getattr(coordinator.device, "cloud_online", None)
    ):
        entities.append(CremalinkCloudConnectionSensor(coordinator, entry))

    # Bits 8 and 11 had other keys before the library named them.
    migrate_unique_ids(
        hass,
        "binary_sensor",
        {
            f"{entry.entry_id}_switch_{old}": f"{entry.entry_id}_switch_{new}"
            for old, new in _RENAMED_SWITCH_BITS.items()
        },
    )
    async_add_entities(entities)
    # Excluded bits and documented switch bits this model names differently.
    renamed = {bit.key for bit in SWITCH_BITS.values()} - {
        bit.key for bit in switch_table.values()
    }
    remove_entities(
        hass,
        "binary_sensor",
        [f"{entry.entry_id}_switch_{key}" for key in excluded | renamed]
        + [f"{entry.entry_id}_alarm_{key}" for key in excluded],
    )


class CremalinkBinarySensor(
    CoordinatorEntity[CremalinkCoordinator], BinarySensorEntity, RestoreEntity
):
    """Representation of a Cremalink binary sensor."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key, icon, dev_class):
        """Initialize the binary sensor.

        Args:
            coordinator: The data update coordinator.
            entry: The config entry.
            key: The key to identify the sensor data (also its translation key).
            icon: The icon for the sensor.
            dev_class: The device class of the sensor.
        """
        super().__init__(coordinator)
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_icon = icon
        self._attr_device_class = dev_class
        self._attr_entity_category = (
            None if key in _PRIMARY_BINARY_KEYS else EntityCategory.DIAGNOSTIC
        )
        self._connection_type = entry.data.get(CONF_CONNECTION_TYPE)
        self._attr_device_info = device_info(entry, coordinator.device)

        self._standby_cache = None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        # Standby monitor frames carry no evaluatable bits — the live
        # reading lands only after the next wake, so the standby cache is
        # seeded from the restored state (US7: no "unknown" after restart).
        # The saved state itself is often "unknown" (standby already hid
        # the bits when it was persisted) — then the last *known* value
        # survives in the attributes instead.
        last = await self.async_get_last_state()
        if last is None:
            return
        state = last.state
        if state not in ("on", "off"):
            state = last.attributes.get("last_known_state")
        if state in ("on", "off"):
            self._standby_cache = state == "on"

    @property
    def extra_state_attributes(self):
        """Persist the last live reading — it survives "unknown" states.

        ``_standby_cache`` is updated on every successful read, so this
        attribute always carries the newest confirmed bit even when the
        visible state is unknown (standby frames without bits).
        """
        if self._standby_cache is None:
            return None
        return {"last_known_state": "on" if self._standby_cache else "off"}

    @property
    def available(self):
        """Unavailable only after the consecutive-failure threshold (T045)."""
        if not self.coordinator.data:
            return False
        if self.coordinator.consecutive_failures >= self.coordinator.failure_threshold:
            return False
        return super().available

    @property
    def is_on(self):
        """Return True if the binary sensor is on.

        While the machine is in a standby-like status it stops evaluating
        alarm/switch bits — a latched bit (e.g. alarm bit 0 on standby
        frames) must not surface as a problem. The last live reading is
        retained instead (T044/FR-034).
        """
        status = getattr(self.coordinator.data, "status_name", None)
        if status in STANDBY_STATUSES:
            if self._key == "is_busy":
                # The action byte stays latched from the last drink in
                # standby — the machine is not actually busy.
                return False
            return self._standby_cache
        value = self._read()
        if value and self._key in self.coordinator.resolved_flags:
            value = False  # newer data shows it is over
        if value is not None:
            self._standby_cache = value
        return value

    def _read(self):
        return getattr(self.coordinator.data, self._key, None)


class CremalinkBitSensor(CremalinkBinarySensor):
    """One documented switch/alarm bit of the monitor frame (diagnostic)."""

    def __init__(
        self,
        coordinator,
        entry,
        source,
        bit,
        icon,
        dev_class,
        enabled_default=None,
        translation_key=None,
    ):
        """Initialize the bit sensor.

        Args:
            coordinator: The data update coordinator.
            entry: The config entry.
            source: ``"switch"`` or ``"alarm"``.
            bit: The :class:`~cremalink.ecam.monitor_bits.BitDef`.
            icon: The icon for the sensor.
            dev_class: The device class of the sensor.
            enabled_default: Whether it starts enabled, default ``bit.common``.
            translation_key: Another name than the one of the bit's key.
        """
        super().__init__(coordinator, entry, f"{source}_{bit.key}", icon, dev_class)
        if translation_key is not None:
            self._attr_translation_key = translation_key
        self._source = source
        self._bit_key = bit.key
        self._attr_entity_registry_enabled_default = (
            bit.common if enabled_default is None else enabled_default
        )

    def _read(self):
        view = self.coordinator.data
        states = getattr(view, f"{self._source}_states", None)
        return states().get(self._bit_key) if callable(states) else None


class CremalinkCloudConnectionSensor(CremalinkBinarySensor):
    """Whether the cloud reaches the machine's Wi-Fi module (diagnostic).

    Off during a Wi-Fi outage: the machine then cannot take commands and its
    reported status is old. The cloud notices an outage only after a while.
    """

    def __init__(self, coordinator, entry):
        super().__init__(
            coordinator,
            entry,
            "cloud_connection",
            "mdi:wifi",
            BinarySensorDeviceClass.CONNECTIVITY,
        )

    @property
    def is_on(self):
        return self.coordinator.cloud_online

    @property
    def available(self):
        return self.coordinator.cloud_online is not None
