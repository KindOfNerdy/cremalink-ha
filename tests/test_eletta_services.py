"""What the Eletta Explore needs differently from machines like the PrimaDonna Soul."""

import pytest
from cremalink.domain.device import RecipeParams
from custom_components.cremalink_ha import eletta_services as mod
from custom_components.cremalink_ha.const import DOMAIN
from custom_components.cremalink_ha.recipe_session import RecipeSession
from homeassistant.helpers import device_registry as dr

from tests.helpers import FakeMonitorData, make_device, make_entry
from tests.helpers import make_coordinator


@pytest.mark.parametrize(
    ("size", "kind"),
    [(0, "standard"), (1, "standard"), (3, "standard"), (4, "my_recipe")]
    + [(255, "standard"), (None, "unknown")],
)
def test_recipe_kind_by_size(size, kind):
    """255 is a to-go drink without a size, not "My"."""
    session = RecipeSession(make_device())
    session.select(80)
    values = {1: 100} if size is None else {1: 100, 27: size}
    session.params = RecipeParams(1, 80, values, "profile", {1: (50, 100, 150)})
    assert session.recipe_kind == kind


@pytest.mark.parametrize(
    ("beverage", "expected"),
    [(2, [1, 2, 9, 15, 13]), (80, [1, 2, 9, 15, 13]), (50, [2, 13]), (100, [2, 13])]
    + [(200, [])],
)
def test_savable_params_of_the_eletta(beverage, expected):
    """Cold and cold to-go drinks keep their amounts."""
    device = make_device(
        publishes_favorites=lambda: True, savable_recipe_params=lambda bid: ()
    )
    assert mod.savable_params(device, beverage) == expected


def test_savable_params_of_other_machines_come_from_the_library():
    device = make_device(savable_recipe_params=lambda bid: (1, 2))
    assert mod.savable_params(device, 2) == [1, 2]


async def _other_machine(hass, **data):
    entry = make_entry()
    entry.add_to_hass(hass)
    device = make_device(current_profile=2)
    coordinator = make_coordinator(hass, device, FakeMonitorData(status_name="ready"))
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "device": device,
        "coordinator": coordinator,
        **data,
    }
    mod.async_setup_services(hass)
    return (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}
        )
        .id
    )


async def test_favorites_of_other_machines_stay_in_home_assistant(hass):
    stored = []

    class Store:
        async def async_set(self, profile, ids):
            stored.append((profile, ids))

    device_id = await _other_machine(hass, favorites=Store())
    await hass.services.async_call(
        DOMAIN,
        "set_favorites",
        {"device_id": device_id, "favorites": [7, 1]},
        blocking=True,
    )
    assert stored == [(2, [7, 1])]


async def test_save_drink_of_other_machines_uses_the_confirmed_save(hass, monkeypatch):
    calls = []

    async def _save(hass, call):
        calls.append(dict(call.data))

    monkeypatch.setattr(mod.upstream_services, "_async_save_drink", _save)
    device_id = await _other_machine(hass)
    await hass.services.async_call(
        DOMAIN,
        "save_drink",
        {"device_id": device_id, "beverage": 2, "coffee": 150},
        blocking=True,
    )
    assert calls == [
        {"device_id": device_id, "beverage": 2, "coffee": 150.0, "brew": False}
    ]
