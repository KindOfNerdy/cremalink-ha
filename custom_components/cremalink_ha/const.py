"""Constants for the Cremalink Home Assistant integration."""

from homeassistant.helpers.entity import DeviceInfo

DEVICE_NAME = "device_name"

DOMAIN = "cremalink_ha"
CONF_ADDON_URL = "addon_url"
CONF_DSN = "dsn"
CONF_LAN_KEY = "lan_key"
CONF_DEVICE_IP = "device_ip"
CONF_DEVICE_MAP = "device_map"

CONF_CONNECTION_TYPE = "connection_type"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_TOKEN_FILE = "token_file"

# Cloud-assisted onboarding (cloud login replaces manual device-map/DSN entry)
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_REGION = "region"
CONF_MANUAL_SETUP = "manual_setup"
DEFAULT_REGION = (
    "EU"  # only region with valid app credentials for v1 — see research.md #1
)

CONNECTION_LOCAL = "local"
CONNECTION_CLOUD = "cloud"

DEFAULT_ADDON_URL = "http://localhost:10280"
CUSTOM_MAP_DIR = "cremalink_custom_maps"
TOKEN_DIR = "cremalink_tokens"
DEFAULT_MONITOR_POLL_INTERVAL = 5
DEFAULT_NUDGER_POLL_INTERVAL = 1

# Embedded local server (spec: 002-embedded-local-server) — replaces the
# Supervisor add-on as the local connection mechanism.
CONF_CONNECTION_MODE = "connection_mode"
CONNECTION_MODE_EMBEDDED = "embedded"
CONF_ADVERTISED_IP = "advertised_ip"
#: How often (minutes) the recipe list is read again from the cloud; 0 = never.
CONF_CATALOG_REFRESH_MINUTES = "catalog_refresh_minutes"
DEFAULT_CATALOG_REFRESH_MINUTES = 30
MAX_CATALOG_REFRESH_MINUTES = 240


def catalog_ready_signal(entry_id: str) -> str:
    """Dispatcher signal: the cloud catalogue snapshot was seeded."""
    return f"{DOMAIN}_catalog_ready_{entry_id}"


def device_info(entry, device) -> DeviceInfo:
    """Shared device registry info — model comes from the device map.

    ``model_name`` is map data (``None`` when the map does not name the
    model); the firmware version is set separately via the device
    registry once ``firmware_info`` resolves.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="DeLonghi",
        model=getattr(device, "model_name", None),
    )


DEFAULT_LOCAL_SERVER_PORT = 10280
LOCAL_SERVER_PORT_FALLBACK_RANGE = 50
REPAIR_RECONFIGURE_REQUIRED = "reconfigure_required"

#: Statuses during which the machine stops evaluating alarm/switch/accessory
#: bytes — latched values must not surface as live readings (T044/FR-034).
STANDBY_STATUSES = {"in_standby", "going_to_sleep", "sleeping", "deep_sleep"}

#: Status shown when the machine stopped reporting its state: a command that
#: changes it got no new monitor frame, or it claims to be awake for longer
#: than its auto-off allows. Frames are event-driven, so an old frame alone
#: proves nothing. Seen live: the machine still carries out commands and
#: answers reads, only the monitor frames stop until it is power-cycled.
NO_RESPONSE_STATUS = "no_response"

#: Status shown while the cloud reports the machine's Wi-Fi module offline
#: (e.g. a Wi-Fi outage): commands cannot reach it, its status is old. The
#: app shows the machine as offline on the same cloud state.
OFFLINE_STATUS = "offline"

#: How often the cloud connection state of the Wi-Fi module is read again
#: (one cloud request; the machine is not contacted).
CONNECTION_CHECK_SECONDS = 60

#: Time a state-changing command (power, brew, stop) gets to produce a new
#: monitor frame. The machine answers within ~30 s over the cloud (waking up
#: 30 s, a brew ~28 s); the app waits up to 60 s for power-on.
REPLY_TIMEOUT_SECONDS = 90

#: How long after the last command or recipe choice the app-id registration
#: is kept warm. Like the app, which refreshes it only while it is open, so
#: nothing is sent to a machine nobody uses.
KEEP_ALIVE_AFTER_ACTIVITY_SECONDS = 10 * 60

#: Auto-off option index -> minutes (param 0x003E). Unknown index: the longest.
AUTO_OFF_MINUTES = {0: 15, 1: 30, 2: 60, 3: 180}

#: Slack on top of the auto-off time before an awake status counts as stale.
#: Any use at the machine sends a frame and restarts the timer, so a few
#: minutes are enough; the auto-off itself normally reports "going to sleep".
AUTO_OFF_GRACE_MINUTES = 5

#: Monitor flag and the counter that can prove it outdated: a fill level below
#: the limit, published after the frame, means the grounds container was
#: emptied since (the machine reported "full" at 72 % and at 93 %).
GROUNDS_FULL_FLAG = "is_waste_container_full"
GROUNDS_LEVEL_COUNTER = "grounds_container_percentage"
GROUNDS_EMPTIED_BELOW = 50

#: Statuses in which the machine cannot start a drink (asleep or still waking).
NOT_READY_STATUSES = STANDBY_STATUSES | {"waking_up"}

#: Statuses in which the monitor's action byte does not mean "a drink is
#: being brewed": the standby family (the byte stays latched), waking up, the
#: power-on/off rinse and the milk carafe clean (status 12, about 25 s).
#: Button availability must not follow it there.
NOT_BREWING_STATUSES = NOT_READY_STATUSES | {"rinsing", "cleaning_milk"}

#: Device-map commands that have an entity translation (``cmd_<command>``).
#: Commands of custom maps fall back to a generated English name.
TRANSLATED_COMMANDS = frozenset(
    {
        "americano",
        "brew_over_ice",
        "caffe_latte",
        "cappuccino",
        "cappuccino_mix",
        "cappuccino_plus",
        "coffee",
        "coffee_pot",
        "cold_brew",
        "cold_brew_cappuccino",
        "cold_brew_cappuccino_mug",
        "cold_brew_latte",
        "cold_brew_latte_mug",
        "cold_brew_mug",
        "cold_brew_pot",
        "cold_brew_to_mix",
        "cortado",
        "doppio_plus",
        "double_espresso",
        "espresso",
        "espresso_macchiato",
        "espresso_soul",
        "flat_white",
        "hot_milk",
        "hot_water",
        "iced_americano",
        "iced_caffe_latte",
        "iced_cappuccino",
        "iced_cappuccino_mix",
        "iced_cold_milk",
        "iced_flat_white",
        "iced_latte_macchiato",
        "latte_macchiato",
        "long_coffee",
        "mug_americano",
        "mug_caffe_latte",
        "mug_cappuccino",
        "mug_cappuccino_mix",
        "mug_flat_white",
        "mug_hot_milk",
        "mug_iced_americano",
        "mug_iced_caffe_latte",
        "mug_iced_cappuccino",
        "mug_iced_cappuccino_mix",
        "mug_iced_cold_milk",
        "mug_iced_flat_white",
        "mug_iced_latte_macchiato",
        "mug_latte_macchiato",
        "mug_over_ice",
        "over_ice_espresso",
        "stop",
        "tea",
    }
)

#: Statuses in which the drink buttons are unavailable: asleep or waking up.
#: ``going_to_sleep`` is deliberately absent — the transition into standby
#: must not grey the buttons out, only reaching standby does.
BUTTON_UNAVAILABLE_STATUSES = (STANDBY_STATUSES - {"going_to_sleep"}) | {"waking_up"}


#: Machine settings Home Assistant exposes as entities. The coordinator polls
#: only the datapoints behind these, so a setting the library adds changes
#: nothing here until it is listed.
#: Setting selects: (setting key, suffix). The suffix is the unique-id tail
#: and the entity translation key (name and option labels).
SETTING_SELECTS = [
    ("auto_off", "setting_auto_off"),
    ("water_hardness", "setting_water_hardness"),
    ("temperature", "setting_temperature"),
]

#: Bit-setting switches: (setting key, suffix, icon).
SETTING_SWITCHES = [
    ("beep", "setting_beep", "mdi:vibrate"),
    ("energy_saving", "setting_energy_saving", "mdi:leaf"),
]
