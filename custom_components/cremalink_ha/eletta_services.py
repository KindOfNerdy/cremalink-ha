"""Actions of the Cremalink integration, for machines like the Eletta Explore.

Such a machine keeps its own favorites and takes recipe writes over the cloud.
For other machines ``save_drink`` and ``set_favorites`` go to ``services``.

``cremalink_ha.brew`` brews one drink in a single call: the drink plus
optional amounts. Amounts left out come from the recipe stored in the
active profile; given amounts are clamped to the machine's limits for that
drink. Nothing is saved on the machine — it is a one-off brew, like the
recipe picker with its sliders.

``cremalink_ha.set_favorites`` writes the profile's favourite drinks: the
complete list in favourite order, by drink name, command or id.

``cremalink_ha.save_recipe`` creates or changes one of the six custom recipes
the way the Coffee Link app does: from ingredients (coffee, milk, water, strength,
froth, milk first), name and picture, optionally pouring it. ``cremalink_ha.get_recipe``
returns what a place holds now, ``cremalink_ha.delete_recipe`` empties it.

``cremalink_ha.refresh_recipes`` reads the recipe list (names, pictures,
favorites) from the cloud again right now; it is also done every few minutes.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # HA types action schemas as probatio; same pattern as config_flow.
    import probatio as vol
else:
    try:
        import probatio as vol
    except ImportError:  # older HA ships only voluptuous
        import voluptuous as vol
from cremalink.ecam.custom_recipe import (
    Ingredients,
    compose_custom_recipe,
    describe_custom_recipe,
)
from cremalink.domain.device import RecipeParams
from cremalink.ecam.builder import beverage_type
from cremalink.ecam.params import PARAMS, is_bean_beverage, to_raw
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later

from .brewing import (
    async_drink_label,
    async_raise_brew_problems,
    custom_icons,
    custom_names,
    machine_error,
    unreachable_error,
    raise_unless_ready,
    resolve_beverage,
    stored_params,
)
from .const import DOMAIN
from . import services as upstream_services

_LOGGER = logging.getLogger(__name__)

SERVICE_BREW = "brew"
SERVICE_SET_FAVORITES = "set_favorites"
SERVICE_REFRESH_RECIPES = "refresh_recipes"
SERVICE_SAVE_RECIPE = "save_recipe"
SERVICE_DELETE_RECIPE = "delete_recipe"
SERVICE_GET_RECIPE = "get_recipe"
SERVICE_SAVE_DRINK = "save_drink"
ATTR_DEVICE_ID = "device_id"
ATTR_BEVERAGE = "beverage"
ATTR_FAVORITES = "favorites"
ATTR_PROFILE = "profile"
ATTR_SLOT = "slot"
ATTR_NAME = "name"
ATTR_ICON = "icon"
ATTR_BREW = "brew"

#: Action field -> recipe parameter id (display units, see ``PARAMS``).
AMOUNT_FIELDS = {
    "coffee": 1,
    "taste": 2,
    "milk": 9,
    "water": 15,
    "tea_temperature": 13,
}

BREW_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_BEVERAGE): vol.Any(cv.positive_int, cv.string),
        **{vol.Optional(field): vol.Coerce(float) for field in AMOUNT_FIELDS},
    }
)


SET_FAVORITES_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_FAVORITES): vol.All(
            cv.ensure_list, [vol.Any(cv.positive_int, cv.string)]
        ),
        vol.Optional(ATTR_PROFILE): cv.positive_int,
    }
)

SAVE_RECIPE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_SLOT): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
        vol.Required(ATTR_NAME): vol.All(cv.string, vol.Length(min=1, max=10)),
        vol.Required(ATTR_ICON): vol.All(vol.Coerce(int), vol.Range(min=0, max=25)),
        vol.Optional(ATTR_BREW, default=False): cv.boolean,
        # Ingredients like in the Coffee Link app; 0 switches one off, left out keeps it.
        vol.Optional("coffee"): vol.All(vol.Coerce(int), vol.Range(min=0, max=180)),
        vol.Optional("taste"): vol.All(vol.Coerce(int), vol.Range(min=0, max=5)),
        vol.Optional("milk"): vol.All(vol.Coerce(float), vol.Range(min=0, max=108)),
        vol.Optional("froth"): vol.All(vol.Coerce(int), vol.Range(min=0, max=2)),
        vol.Optional("milk_first"): cv.boolean,
        vol.Optional("water"): vol.All(vol.Coerce(int), vol.Range(min=0, max=300)),
    }
)

SAVE_DRINK_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_BEVERAGE): vol.Any(cv.positive_int, cv.string),
        vol.Optional(ATTR_BREW, default=False): cv.boolean,
        **{vol.Optional(field): vol.Coerce(float) for field in AMOUNT_FIELDS},
    }
)

GET_RECIPE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_SLOT): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
    }
)

DELETE_RECIPE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_SLOT): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
    }
)

REFRESH_RECIPES_SCHEMA = vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string})

#: The machine keeps at most 12 favourites per profile.
MAX_FAVORITES = 12

#: Custom recipe place ``n`` (1-6) is drink ``CUSTOM_BASE + n`` (230-235).
CUSTOM_BASE = 229

#: The machine republishes names and favourites with a delay: read the list again
#: right away and once more after this many seconds.
REFRESH_AGAIN_SECONDS = 30

#: Amounts the app does not save for cold and cold to-go drinks (fixed by the machine).
COLD_FIXED_FIELDS = ("coffee", "milk", "water")


def build_overrides(params, amounts: dict[int, float], label: str) -> dict[int, int]:
    """Raw overrides for the given display amounts, clamped to the bounds.

    An amount for a parameter the drink does not have is an error rather
    than silently ignored (milk for an espresso is a typo, not a wish).
    """
    overrides: dict[int, int] = {}
    for param_id, display in amounts.items():
        bounds = params.bounds.get(param_id)
        if bounds is None or param_id not in params.values:
            key = PARAMS[param_id].key
            raise ServiceValidationError(f"{label} has no setting '{key}'")
        low, _default, high = bounds
        raw = to_raw(param_id, display)
        clamped = max(low, min(high, raw))
        if clamped != raw:
            _LOGGER.info(
                "%s: %s %s is outside %s..%s, using %s",
                label,
                PARAMS[param_id].key,
                raw,
                low,
                high,
                clamped,
            )
        overrides[param_id] = clamped
    return overrides


def keeps_own_favorites(device: Any) -> bool:
    """Whether the machine has a favourites list of its own (Eletta Explore)."""
    return bool(device.publishes_favorites())


def savable_params(device: Any, beverage_id: int) -> list[int]:
    """Param ids ``save_drink``/``save_recipe`` can store for a drink, for the card."""
    if not keeps_own_favorites(device):
        return list(device.savable_recipe_params(beverage_id))
    if is_bean_beverage(beverage_id):
        return []  # kept in their own place, not in the profile's recipes
    fixed = (
        COLD_FIXED_FIELDS
        if beverage_type(beverage_id) in ("cold", "to_go_cold")
        else ()
    )
    return [pid for field, pid in AMOUNT_FIELDS.items() if field not in fixed]


def _entry_data(hass: HomeAssistant, device_id: str) -> dict:
    device_entry = dr.async_get(hass).async_get(device_id)
    if device_entry is not None:
        for domain, entry_id in device_entry.identifiers:
            if domain == DOMAIN and entry_id in hass.data.get(DOMAIN, {}):
                return hass.data[DOMAIN][entry_id]
    raise ServiceValidationError(f"No Cremalink machine for device {device_id}")


def _machine_in_use(hass: HomeAssistant, call: ServiceCall) -> dict:
    """Entry data for an action that sends to the machine (refused while offline)."""
    data = _entry_data(hass, call.data[ATTR_DEVICE_ID])
    data["coordinator"].start_command()
    return data


#: A failure message: translation key and placeholders (``error`` is added).
Failure = tuple[str, dict[str, Any]]


async def _async_machine_job(hass: HomeAssistant, failure: Failure, func, *args):
    """Run a machine call in the executor with the actions' error handling.

    Bad input becomes a validation error, a lost connection or machine error
    the ``failure`` message with its reason; our own messages pass unchanged.
    """
    try:
        return await hass.async_add_executor_job(func, *args)
    except HomeAssistantError:
        raise
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except (OSError, RuntimeError) as err:
        raise _failure_error(failure, err) from err


def _failure_error(failure: Failure, err: Exception) -> HomeAssistantError:
    key, placeholders = failure
    return unreachable_error(err) or machine_error(key, **placeholders, error=err)


def _raise_unless_confirmed(confirmed, key: str, **placeholders: Any) -> None:
    if not confirmed:
        raise machine_error(key, **placeholders)


async def _async_start_drink(
    hass: HomeAssistant, data: dict, send, failure: Failure
) -> None:
    """Send a drink through the brew switch, so it shows as running at once."""
    switch = data.get("brew_switch")
    if switch is not None and switch.hass is not None:
        try:
            await switch.async_start(send)
        except HomeAssistantError:
            raise
        except (OSError, RuntimeError) as err:
            raise _failure_error(failure, err) from err
        return
    await _async_machine_job(hass, failure, send)
    data["coordinator"].expect_reply()
    await data["coordinator"].async_request_refresh()


#: While the drink runs the machine shows the save late (after the drink,
#: well over a minute); a longer drink takes longer, so confirm with plenty of time.
SAVE_BREW_CONFIRM_SECONDS = 300.0


async def _async_save(
    hass: HomeAssistant,
    data: dict,
    failure: Failure,
    save,
    confirm,
    brew_send,
    label: str,
    not_confirmed: tuple[str, dict],
) -> None:
    """Save a recipe, and with ``brew_send`` brew it at once (one flow for all drinks).

    Like the app, saving and brewing are two separate frames; the machine takes
    the brew right after the save, so the drink starts
    without waiting ~30 s for the save to show in the cloud. The save is still
    confirmed afterwards; a missing confirmation is reported (the drink runs).
    """
    if brew_send is None:
        confirmed = await _async_machine_job(hass, failure, save, True)
        _raise_unless_confirmed(confirmed, not_confirmed[0], **not_confirmed[1])
        return
    await _async_machine_job(hass, failure, save, False)
    await _async_start_drink(
        hass, data, brew_send, ("saved_not_started", {"drink": label})
    )
    confirmed = await _async_machine_job(hass, failure, confirm)
    _raise_unless_confirmed(confirmed, "not_confirmed_saved_running", drink=label)


async def _async_brew(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _machine_in_use(hass, call)
    device, coordinator = data["device"], data["coordinator"]
    raise_unless_ready(coordinator.data)
    beverage_id = resolve_beverage(device, call.data[ATTR_BEVERAGE])
    amounts = {
        AMOUNT_FIELDS[field]: call.data[field]
        for field in AMOUNT_FIELDS
        if field in call.data
    }
    label = await async_drink_label(hass, device, call.data[ATTR_BEVERAGE], beverage_id)

    def _prepare():
        params = stored_params(device, beverage_id, label)
        return params, build_overrides(params, amounts, label)

    failure = ("brew_failed", {"drink": label})
    params, overrides = await _async_machine_job(hass, failure, _prepare)
    await async_raise_brew_problems(
        hass,
        device,
        coordinator,
        {**params.values, **overrides},
        beverage_id,
        label,
    )
    send = partial(device.brew, beverage_id, overrides=overrides or None, params=params)
    await _async_start_drink(hass, data, send, failure)


async def _async_set_favorites(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _entry_data(hass, call.data[ATTR_DEVICE_ID])
    device, coordinator = data["device"], data["coordinator"]
    on_machine = keeps_own_favorites(device)
    if on_machine:
        _machine_in_use(hass, call)
        raise_unless_ready(coordinator.data, idle=False)
    drinks = call.data[ATTR_FAVORITES]
    if len(drinks) > MAX_FAVORITES:
        raise ServiceValidationError(
            f"At most {MAX_FAVORITES} favourites are possible, got {len(drinks)}."
        )
    ids = [resolve_beverage(device, drink) for drink in drinks]
    if len(set(ids)) != len(ids):
        raise ServiceValidationError("A drink is listed twice in the favourites.")
    profile = call.data.get(ATTR_PROFILE)
    if not on_machine:
        await data["favorites"].async_set(profile or device.current_profile or 1, ids)
        coordinator.async_update_listeners()
        return

    def _write() -> bool:
        return device.set_favorite_beverages(ids, profile)

    confirmed = await _async_machine_job(hass, ("favorites_failed", {}), _write)
    _raise_unless_confirmed(confirmed, "not_confirmed_favorites")
    _refresh_after_write(hass, data)
    coordinator.async_update_listeners()


def _refresh_after_write(hass: HomeAssistant, data: dict) -> None:
    """Show the change at once and read the recipe list from the cloud again."""
    if (notify := data.get("catalog_changed")) is not None:
        notify()
    refresh = data.get("refresh_catalog")
    if refresh is None:
        return
    hass.async_create_task(refresh())

    @callback
    def _again(_now) -> None:
        # In the event loop: a plain function would run in a worker thread,
        # where creating the task fails.
        hass.async_create_task(refresh())

    async_call_later(hass, REFRESH_AGAIN_SECONDS, _again)


def _reload_if_selected(data: dict, beverage_id: int) -> None:
    """The stored values of the selected drink changed: reload them (staged changes are saved)."""
    session = data.get("recipe_session")
    if session is not None and session.selected_beverage == beverage_id:
        session.select(beverage_id)


def _stored_ingredients(device, slot: int) -> Ingredients:
    """The custom place's stored recipe, read live (nothing is guessed from old data)."""
    return describe_custom_recipe(stored_params(device, CUSTOM_BASE + slot).values)


async def _async_save_recipe(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _machine_in_use(hass, call)
    device, coordinator = data["device"], data["coordinator"]
    brew = call.data[ATTR_BREW]
    # Like the app: recipes are saved only while the machine is ready and idle.
    raise_unless_ready(coordinator.data)
    slot = call.data[ATTR_SLOT]
    name, icon = call.data[ATTR_NAME], call.data[ATTR_ICON]

    def _compose():
        current = _stored_ingredients(device, slot)
        given = call.data
        ingredients = replace(
            current,
            **{
                key: value
                for key, value in {
                    "coffee": given.get("coffee"),
                    "taste": given.get("taste"),
                    "milk": None if "milk" not in given else to_raw(9, given["milk"]),
                    "froth": given.get("froth"),
                    "milk_first": given.get("milk_first"),
                    "water": given.get("water"),
                }.items()
                if value is not None
            },
        )
        return compose_custom_recipe(ingredients)

    failure = ("recipe_save_failed", {})
    values = await _async_machine_job(hass, failure, _compose)
    beverage_id = CUSTOM_BASE + slot
    if brew:
        await async_raise_brew_problems(
            hass, device, coordinator, values, beverage_id, name
        )

    def _save(confirm: bool) -> bool:
        return device.save_custom_recipe(slot, name, icon, values, confirm=confirm)

    def _confirm() -> bool:
        return device.confirm_custom_recipe(
            slot, name, icon, values, timeout=SAVE_BREW_CONFIRM_SECONDS
        )

    # Brewed with exactly the saved values (the cloud still holds the old ones).
    brew_send = (
        partial(
            device.brew,
            beverage_id,
            params=RecipeParams(
                device.current_profile or 1, beverage_id, dict(values), "profile", {}
            ),
        )
        if brew
        else None
    )
    try:
        await _async_save(
            hass,
            data,
            failure,
            _save,
            _confirm,
            brew_send,
            name,
            ("not_confirmed_recipe", {}),
        )
    finally:
        _refresh_after_write(hass, data)
        _reload_if_selected(data, beverage_id)
        coordinator.async_update_listeners()


async def _async_save_drink(hass: HomeAssistant, call: ServiceCall) -> None:
    """Keep changed values of a standard drink in the active profile (app: save)."""
    if not keeps_own_favorites(_entry_data(hass, call.data[ATTR_DEVICE_ID])["device"]):
        await upstream_services._async_save_drink(hass, call)
        return
    data = _machine_in_use(hass, call)
    device, coordinator = data["device"], data["coordinator"]
    raise_unless_ready(coordinator.data)
    beverage_id = resolve_beverage(device, call.data[ATTR_BEVERAGE])
    label = await async_drink_label(hass, device, call.data[ATTR_BEVERAGE], beverage_id)
    if CUSTOM_BASE < beverage_id <= CUSTOM_BASE + 6:
        raise ServiceValidationError(f"{label} is a custom recipe: use save_recipe.")
    if is_bean_beverage(beverage_id):
        raise ServiceValidationError(f"{label}: Bean Adapt drinks cannot be saved.")
    if beverage_type(beverage_id) in ("cold", "to_go_cold"):
        fixed = [field for field in COLD_FIXED_FIELDS if field in call.data]
        if fixed:
            raise ServiceValidationError(
                f"{label}: the machine keeps {', '.join(fixed)} fixed for cold drinks."
            )
    amounts = {
        AMOUNT_FIELDS[field]: call.data[field]
        for field in AMOUNT_FIELDS
        if field in call.data
    }
    brew = call.data[ATTR_BREW]

    def _read():
        params = stored_params(device, beverage_id, label)
        return params, {**params.values, **build_overrides(params, amounts, label)}

    failure = ("save_failed", {"drink": label})
    params, values = await _async_machine_job(hass, failure, _read)
    if brew:
        # Checked before saving, so a drink that cannot start is not half done.
        await async_raise_brew_problems(
            hass, device, coordinator, values, beverage_id, label
        )

    def _save(confirm: bool) -> bool:
        return device.save_profile_recipe(beverage_id, values, confirm=confirm)

    def _confirm() -> bool:
        return device.confirm_profile_recipe(
            beverage_id, values, timeout=SAVE_BREW_CONFIRM_SECONDS
        )

    # Brewed like the brew switch: with exactly the saved values.
    brew_send = (
        partial(device.brew, beverage_id, params=replace(params, values=values))
        if brew
        else None
    )
    try:
        await _async_save(
            hass,
            data,
            failure,
            _save,
            _confirm,
            brew_send,
            label,
            ("not_confirmed_drink", {"drink": label}),
        )
    finally:
        _reload_if_selected(data, beverage_id)
        coordinator.async_update_listeners()


async def _async_get_recipe(hass: HomeAssistant, call: ServiceCall) -> dict:
    """The stored ingredients of a custom place (for the card's form)."""
    # Read from the cloud copy, so it also works while the machine is offline.
    data = _entry_data(hass, call.data[ATTR_DEVICE_ID])
    data["coordinator"].note_activity()
    device = data["device"]
    slot = call.data[ATTR_SLOT]
    current = await _async_machine_job(
        hass, ("recipe_read_failed", {}), _stored_ingredients, device, slot
    )
    name = custom_names(device).get(CUSTOM_BASE + slot, "")
    icons = custom_icons(device)
    empty = not (current.coffee or current.milk or current.water)
    return {
        "slot": slot,
        "empty": empty,
        "name": "" if empty else name,
        "icon": icons.get(CUSTOM_BASE + slot),
        "coffee": current.coffee,
        "taste": current.taste,
        "milk": current.milk / 10,
        "froth": current.froth,
        "milk_first": current.milk_first,
        "water": current.water,
    }


async def _async_delete_recipe(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _machine_in_use(hass, call)
    device, coordinator = data["device"], data["coordinator"]
    raise_unless_ready(coordinator.data)
    slot = call.data[ATTR_SLOT]
    confirmed = await _async_machine_job(
        hass, ("recipe_delete_failed", {}), device.delete_custom_recipe, slot
    )
    _raise_unless_confirmed(confirmed, "not_confirmed_delete")
    _refresh_after_write(hass, data)
    coordinator.async_update_listeners()


async def _async_refresh_recipes(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _entry_data(hass, call.data[ATTR_DEVICE_ID])
    refresh = data.get("refresh_catalog")
    if refresh is None:
        raise HomeAssistantError("The recipe list cannot be read for this machine.")
    await refresh()


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions once."""
    if hass.services.has_service(DOMAIN, SERVICE_BREW):
        return

    async def _handle_brew(call: ServiceCall) -> None:
        await _async_brew(hass, call)

    async def _handle_set_favorites(call: ServiceCall) -> None:
        await _async_set_favorites(hass, call)

    async def _handle_save_recipe(call: ServiceCall) -> None:
        await _async_save_recipe(hass, call)

    async def _handle_save_drink(call: ServiceCall) -> None:
        await _async_save_drink(hass, call)

    async def _handle_get_recipe(call: ServiceCall) -> dict:
        return await _async_get_recipe(hass, call)

    async def _handle_delete_recipe(call: ServiceCall) -> None:
        await _async_delete_recipe(hass, call)

    async def _handle_refresh_recipes(call: ServiceCall) -> None:
        await _async_refresh_recipes(hass, call)

    hass.services.async_register(DOMAIN, SERVICE_BREW, _handle_brew, schema=BREW_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_SAVE_RECIPE, _handle_save_recipe, schema=SAVE_RECIPE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SAVE_DRINK, _handle_save_drink, schema=SAVE_DRINK_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_RECIPE,
        _handle_get_recipe,
        schema=GET_RECIPE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DELETE_RECIPE,
        _handle_delete_recipe,
        schema=DELETE_RECIPE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH_RECIPES,
        _handle_refresh_recipes,
        schema=REFRESH_RECIPES_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_FAVORITES,
        _handle_set_favorites,
        schema=SET_FAVORITES_SCHEMA,
    )
