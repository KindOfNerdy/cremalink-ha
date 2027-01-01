# <img src="icon.png" alt="Cremalink Logo" height="45" style="vertical-align: middle; margin-right: 10px;"> Cremalink for Home Assistant

**A Home Assistant integration for monitoring and controlling IoT coffee machines via Cremalink.**

## Eletta Explore fork

[![GitHub stars](https://img.shields.io/github/stars/KindOfNerdy/cremalink-ha?style=social)](https://github.com/KindOfNerdy/cremalink-ha)

This fork adds what the De'Longhi **Eletta Explore** needs over the cloud (it has no LAN mode): commands that reliably reach the machine, counters and care values, brewing with your own values, saving them in the profile, custom recipes and favorites, like in the Coffee Link app. The changes go to [lodzen/cremalink-ha](https://github.com/lodzen/cremalink-ha) and [lodzen/cremalink](https://github.com/lodzen/cremalink) as pull requests, part of them is already merged there. Once everything is upstream, this fork is no longer needed.

Developed with an Eletta Explore (ECAM452). Other machines should work as in the original, but are untested with this fork.

**Home Assistant 2026.11 and later (Marketplace):**

1. Add the repository (*Add from link*, `https://github.com/KindOfNerdy/cremalink-ha`):

   [![Open your Home Assistant instance and show your custom repositories in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repositories.svg)](https://my.home-assistant.io/redirect/marketplace_repositories/)

2. Install the integration and restart Home Assistant:

   [![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=KindOfNerdy&repository=cremalink-ha&category=integration)

3. Set it up and sign in with your Coffee Link account:

   [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cremalink_ha)

**Earlier versions:** add the repository in HACS as a custom repository of type *Integration*, then download it.

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=KindOfNerdy&repository=cremalink-ha&category=integration)

Already using lodzen's version? Remove it in the Marketplace (or HACS) first, then add this one and restart; your setup stays.

A dashboard card for it: [KindOfNerdy/cremalink-card](https://github.com/KindOfNerdy/cremalink-card). Problems with the fork go to [this repository's issues](https://github.com/KindOfNerdy/cremalink-ha/issues).

If this fork saves you time, a ⭐ on GitHub helps others with an Eletta find it. And if you like, you can [buy me a coffee on Ko-fi](https://ko-fi.com/kindofnerdy) ☕

*Everything below is the original README.*


[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?category=integration&repository=cremalink-ha&owner=lodzen)
[![License](https://img.shields.io/github/license/lodzen/cremalink-ha?style=for-the-badge&color=success)](LICENSE)
[![Source Code](https://img.shields.io/badge/Source-GitHub-black?style=for-the-badge&logo=github)](https://github.com/lodzen/cremalink-ha)

---

## ✨ Overview

This integration connects your Home Assistant instance to the **Cremalink** ecosystem, allowing for real-time state monitoring and control of smart coffee machines. Local (LAN) connectivity is handled by a built-in, embedded server hosted directly by the integration — **no separate add-on is required**.

> [!NOTE] 
> This project was developed with a result-oriented approach, primarily optimized for the **De'Longhi PrimaDonna Soul**. While the architecture is designed to be extensible, some logic may currently be tightly coupled to this specific model.
>
> The goal is to make the library fully generic. If you encounter issues with other machines, contributions are highly encouraged!

> [!NOTE]
> **cremalink-ha** acts solely as a bridge to Home Assistant. Device management (e.g., adding new machines) is handled exclusively via the main **[cremalink](https://github.com/lodzen/cremalink)** project. Please set up your devices there before using this integration.
---

<!-- ha-marketplace:exclude-start -->
## 🚀 Installation

### 1. Install the Integration

**Via the Home Assistant Marketplace or HACS (recommended):**
1.  Click the repository badge above — it opens the Marketplace on current Home Assistant versions and HACS on older ones — or manually add this repository as a custom repository.
2.  Install **Cremalink**.
3.  No restart is needed before the initial setup when installing through the Marketplace. Restart only when Home Assistant asks you to, for example after an update.

**Manual Installation:**
1.  Copy the `custom_components/cremalink_ha` folder to your `config/custom_components/` directory.
2.  Restart Home Assistant.

> [!NOTE]
> The **Cremalink Server Add-on** is deprecated for this integration — local mode
> now runs entirely in-process, with no Supervisor add-on to install, configure, or
> keep running. If you have an existing add-on-based setup, see
> [Upgrading from the add-on](#-upgrading-from-the-add-on) below.

---
<!-- ha-marketplace:exclude-end -->

## ⚙️ Configuration

[![Open your Home Assistant instance and start setting up Cremalink.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cremalink_ha)

1.  Navigate to **Settings** > **Devices & Services**.
2.  Click **Add Integration**.
3.  Search for **Cremalink**.
4.  Sign in with your Cremalink cloud account email and password. The integration
    automatically discovers your coffee machine(s), detects the correct model, and
    connects locally (via the built-in embedded server) whenever LAN details are
    available, falling back to the cloud connection otherwise — no device map,
    DSN, LAN key, or add-on to set up.
5.  Don't have (or don't want to use) a cloud account? Check **Advanced setup** on
    the first screen to fall back to the previous manual flow: picking a device map
    and entering the DSN/LAN key/IP (local) or a refresh token (cloud) by hand.

### Entities

Beyond the monitor sensors, binary sensors, and the power switch, the
integration exposes:

- **Statistics sensors** (local connections only): native `0xA2` usage
  counters — total beverages, per-drink counts, descales, milk cleans,
  filter changes, and total water (litres). Fetched on a slow ~5-minute
  lane; cloud entries on `native` maps get none (the Ayla cache is
  stale there). `cloud_counters` maps (e.g. Eletta-family machines
  without LAN support) expose their counters on cloud entries instead,
  plus how full the grounds container is and how much is left until
  descaling and of the water filter (in %), and aborted, iced and cold brew totals
  where the map lists those datapoints.
- **Freshness sensors** (diagnostic timestamps): "Last report" is when the
  machine last reported its status; on `cloud_counters` maps "Statistics
  updated" shows when the cloud last received the counters. Counters
  reach the cloud only now and then, so this tells how old they are.
  Both keep their last value while the machine sleeps or is unreachable.
- **"Not reporting" status**: the status sensor switches to "Not reporting"
  (and the power switch to unknown) when a power, brew or stop command
  brings no new status from the machine within 90 seconds, or when it
  claims to be awake for longer than its auto-off time plus 5 minutes.
  The machine then usually still carries out commands, it just no longer
  says what it is doing; warnings keep their last value, but no longer
  stop a drink (they are only logged, since they may be long fixed). The next status
  it sends ends this; switching the machine off and on at the mains
  switch brings the reports back.
- **"Offline" status** (cloud): about once a minute the integration asks the
  cloud whether the machine's Wi-Fi module is connected (the machine itself
  is not contacted), shown as the diagnostic sensor "Wi-Fi connection".
  While the cloud reports it offline (e.g. during a Wi-Fi outage) the status
  reads "Offline", the power switch is unknown and commands are refused with
  a clear message instead of waiting for the machine. The cloud notices an
  outage only after a few minutes; until then "Not reporting" covers it.
- **Grounds container**: its warning also clears when the fill level among
  the counters drops after the last status, so it does not stay on while
  the machine is not reporting.
- **Profile select**: lists the occupied machine profiles by name;
  changing it sends a session-gated `0xA9` write — the entity only
  shows machine-confirmed selections. The machine's own selected
  profile is also re-read on monitor cycles (param `0x03EE` — reads
  answer even in standby), so changes made on the machine's panel show
  up in the entity.
- **Settings selects**: auto-off time, water hardness and coffee
  temperature (only the levels the model offers), writable via
  session-gated `0x90` commands with read-back confirmation.
- **Bean System select** (BeanAdapt machines only): lists the configured
  bean systems by the names you assigned on the machine (read from the
  `d25x` bean blobs). Changing it sends the session-gated `0xB9` select
  frame, live-verified on a PrimaDonna Soul ECAM610 (firmware
  `Millcore_demo 2.0.0`) by switching between two configured BeanAdapt
  systems and restoring the original selection. Bean names themselves are
  read-only: the `0xBB` name write is not implemented.
- **Firmware** (diagnostic): the Wi-Fi module's firmware as a sensor
  (with the date the cloud last updated it); the machine's own firmware
  shows on the device page. Read once at startup from the cloud — a
  changed value after a restart means the cloud installed an update; the
  cloud does not announce pending updates.
- **Settings switches** (device *Configuration* section): beep tone and
  energy saving — boolean flags merged into the shared user-config
  parameter via session-gated `0x90` writes with read-back confirmation.
- **Connection to the machine** (cloud machines with an app-id
  registration, e.g. the ECAM452): Home Assistant renews its registration
  for 10 minutes after a command or after choosing or adjusting a drink,
  as long as the machine is on. The machine then drops it about 5 minutes
  later, and the De'Longhi app can connect again. The first command after
  a longer break registers first and can take up to about half a minute.
- **Recipe select + Brew switch**: the single brew surface. Pick any
  machine-catalogued drink in the *Recipe* select — including Bean
  Adapt drinks (e.g. *Espresso Soul*), which brew with the bean
  currently selected on the machine — then turn on *Brew*. The previous
  per-drink buttons are gone: brewing now flows through the select.
  Mug sizes of another drink (e.g. the ECAM452 to-go variants) appear
  only when the machine publishes a recipe for them; until the cloud
  catalogue has loaded, or on machines without those recipes, they stay
  out of the list. The select's `option_beverages` attribute maps each
  option to its beverage id, `mug_variant_options` lists the mug sizes
  among them (for cards that group drinks).
  - **Parameter sliders** (number entities): for the selected recipe,
    the user-adjustable parameters (coffee amount, milk, taste,
    temperature…) appear with the machine's own min/default/max bounds,
    preloaded with the values stored under the active profile
    (falling back to machine defaults while the profile read is still
    pending — see the `values_source` attribute). Moving a slider only
    stages the value — nothing is written to the machine when you move
    it. A *Brew* applies the adjustment to that brew only; it is not
    persisted on the machine.
  - **Recipe status sensor**: reports whether the loaded profile recipe is
    `standard`, `my_recipe`, `custom`, or `unknown`. The integration
    derives this from the machine's recipe kind/`INDEX_LENGTH` fact: the
    app marks a normal profile recipe as `my_recipe` when the machine
    republishes `INDEX_LENGTH == 4`. It is a read-only machine state, not
    a mode you can toggle.
  - **Save recipe button**: explicitly persists the slider values into
    the active machine profile (the same effective values the next brew
    would use). The button is available only once the machine-confirmed
    profile values are loaded — never on the descriptor-default fallback —
    and only over a local connection. After a confirmed save the pending
    slider overrides become the new baseline. Saving custom values may
    make the machine/app classify the profile recipe as a *My Recipe*.
    BeanAdapt and inversion recipes are not saveable yet because their
    persistence encoding is unresolved. The Eletta Explore does not get
    this button or *Reset recipe*: use the `cremalink_ha.save_drink`
    action there.
  - **Reset recipe button**: available only for a loaded standard profile
    recipe classified as `my_recipe`. It asks the machine to restore the
    default recipe via the app's `DELETE_BEVERAGE` reset path and then
    refreshes the sliders from the republished recipe. These are the
    factory defaults, not the values stored before (live-verified on the
    PrimaDonna Soul); custom slots are intentionally not deleted through this button.
  - **Safety gate:** after you change the recipe or the active profile,
    the sliders, *Brew* and *Save recipe* stay unavailable until the
    values for the new combination are loaded — the machine never brews
    (or edits) stale values from the previous selection.
  - **Recipe catalogue, fast and quiet**: the recipe list itself is
    static (no machine traffic). Like the official app, the per-recipe
    bounds and the drink-menu order can be loaded with **one** cloud
    request: open the integration's *Configure* dialog and enter your
    cloud e-mail and password once (the password is never stored — only
    the refresh token is kept; entries created through the cloud login
    keep it automatically). Without it — or if the cloud is
    unreachable — the integration falls back to reading the machine over
    the LAN: one request per recipe on first use, then cached. Cloud
    connections load the same snapshot through their own session. The
    current values of a recipe are always read live from the machine.
  - Custom recipes appear under the names given on the machine.
  - The brew switch turns on right away and stays on until the machine
    reports the drink (over the cloud that can take ~30 s); a second tap
    in that time does not start a second drink.
  - Before a drink is sent, the machine's state is checked like the app
    does: a missing or empty water tank, a full or missing grounds
    container, an open door, a blocking alarm or a missing accessory
    (milk carafe, hot water spout) stops it with a message naming the
    cause. Hints such as descale or empty drip tray do not.
- **Stop brewing**: unchanged — available while a brew runs.
- **Brew action** (`cremalink_ha.brew`): one call for automations and
  scripts. Give the machine (`device_id`) and the drink (name, command
  such as `cappuccino`, custom recipe name, or beverage id), optionally
  with `coffee` (ml), `taste`, `milk` (s), `water` (ml) or
  `tea_temperature`. Amounts left out come from the recipe stored in the
  active profile; given ones are clamped to the machine's limits for
  that drink. Nothing is saved on the machine.

  ```yaml
  action: cremalink_ha.brew
  data:
    device_id: <your machine>
    beverage: cappuccino
    coffee: 60
    milk: 25
  ```

- **Favourites action** (`cremalink_ha.set_favorites`): writes the favourite
  drinks of a profile (`profile`, default: the active one). Give the
  machine (`device_id`) and `favorites`, the complete list in favourite
  order, first one first (at most 12; drink name, command, custom recipe
  name or beverage id). The machine replaces its list and the action
  reports an error if it does not confirm. The current list is the
  `favorite_beverages` attribute of the recipe select.

  ```yaml
  action: cremalink_ha.set_favorites
  data:
    device_id: <your machine>
    favorites: [coffee, latte_macchiato, flat_white]
  ```

- **Custom recipe actions** (`cremalink_ha.save_recipe`, `cremalink_ha.get_recipe`,
  `cremalink_ha.delete_recipe`): create, change, read or empty one of the machine's six
  custom recipes (`slot` 1-6), the way the Coffee Link app builds them: from ingredients.
  `save_recipe` takes a `name` (up to 10 characters), an `icon` (the picture number of the
  machine's display; 0-19 are the app's pictures, 20-25 more the machine shows) and the
  ingredients `coffee` (20-180 ml), `taste` (0-5), `milk` (5-108 s), `froth` (0-2),
  `milk_first` and `water` (50-300 ml); 0 switches an ingredient off, ingredients left out
  keep their stored value. `brew: true` also pours it, right after saving (the save is
  confirmed while the drink runs). `get_recipe` returns what a place
  holds now. The machine must be awake; save and delete report an error if the machine does
  not confirm.

  ```yaml
  action: cremalink_ha.save_recipe
  data:
    device_id: <your machine>
    slot: 6
    name: Hot water
    icon: 12
    water: 50
  ```

- **Save drink action** (`cremalink_ha.save_drink`): keeps changed values of a standard
  drink in the active profile, like *save* on the Coffee Link app's brew screen. Give
  `beverage` and the amounts to change (`coffee`, `taste`, `milk`, `water`,
  `tea_temperature`; clamped to the drink's limits); `brew: true` pours it right after
  saving and shows it on the brew switch like a press of it (the save is confirmed while
  the drink runs).
  For cold and cold to-go drinks the machine keeps the coffee, milk and water amounts
  fixed, so those are refused there. Only while the machine is ready and idle.

- **Recipe list refresh**: the list of recipes (names, pictures, favorites) is
  read from the cloud again every 30 minutes (one request, the machine is not
  asked), so recipes created or renamed on the machine or in the app show up
  without a restart. Change the interval (0 to 240 minutes, 0 = off) in the
  integration's *Configure* dialog, or reload right now with the
  `cremalink_ha.refresh_recipes` action (`device_id`).

> **Migrating from per-drink buttons:** automations or dashboards that
> called `button.press` on `button.brew_espresso` (etc.) need updating:
> call `select.select_option` on `select.<machine>_recipe` with the
> drink name, then `switch.turn_on` on `switch.<machine>_brew`. Parameter
> overrides can be staged first via `number.set_value` on the
> `number.<machine>_…` slider entities — or use the single
> `cremalink_ha.brew` action instead.

> **A note on writes:** machine writes are announced through a short
> (~300 s) session, which the integration manages for you. A write can
> take a second or two to confirm and only shows up in the entity once
> the machine acknowledged it — a failed write leaves the previous
> option in place.

> **State across restarts:** entities backed by machine-confirmed state
> (statistics counters, profile/settings selects, bean-system select,
> recipe selection) keep their last value after a Home Assistant
> restart — standby blocks the machine's datapoint reads, so restored
> values are shown until a fresh read lands; restored state never sends
> anything to the machine. Live monitor entities (status, brew,
> progress) always reflect the real machine state and are not
> restored.

---

## ⚙️ Upgrading from the add-on

If you previously set up local mode using the **Cremalink Server Add-on**, that
entry is flagged as needing reconfiguration after upgrading (visible under
**Settings > Repairs**, and via a "Reconfigure" option on the device's config
entry). Your DSN, device name, and device map are reused automatically —
completing the reconfigure step switches the entry to the built-in embedded
server, after which you can uninstall the add-on.

---

## 🛡️ What happens to the embedded server during a reload, restart, or crash?

Since the embedded server runs *inside* Home Assistant's own process, it's
worth being explicit about what's guaranteed in each scenario:

- **Config entry reload / unload / removal** — the embedded server is
  stopped and its port released before the entry finishes unloading. A
  stuck device connection can no longer make this hang: the server's own
  teardown has a short internal bound, and the integration additionally
  wraps every stop with its own bounded timeout, so a reload/removal
  always completes within a few seconds even in the worst case.
- **A full Home Assistant restart** — Home Assistant does not unload
  config entries individually as part of a normal restart; the whole
  process exits and is relaunched by whatever manages it (systemd,
  Docker, the Supervisor, etc.). The operating system reclaims every
  socket and background task on process exit, and the embedded server's
  automatic port-fallback already tolerates binding again immediately
  afterward — no cleanup needs to run for a restart to be safe.
- **A hard crash (power loss, OOM, `SIGKILL`)** — identical outcome to a
  restart: nothing runs, the OS reclaims everything, and the next start
  begins clean.

In short: a problem in the embedded server cannot destabilize Home
Assistant itself in any of these scenarios.

---

## 🤝 Contributing

Contributions are welcome! If you have a machine profile not yet supported, please check the [Project Wiki of the official cremalink repository](https://github.com/lodzen/cremalink/wiki/) on how to add new definitions.

---

## ☕ Credits

This integration builds on the community reverse-engineering work documented in the [cremalink library](https://github.com/lodzen/cremalink#-credits).

### Contributors
* **[KindOfNerdy](https://github.com/KindOfNerdy)** – Eletta Explore (ECAM452) cloud support and Home Assistant reliability fixes: cloud entities, the device-map picker, settings feedback, coordinator shutdown and recipe-loading fixes

*Is a contributor missing or do you have suggestions for improvement? Feel free to open a PR or an issue!*

---

## 💫 Star History

[![Star History Chart](https://api.star-history.com/svg?repos=lodzen/cremalink-ha&type=date&logscale&legend=top-left)](https://www.star-history.com/#lodzen/cremalink-ha&type=date&logscale&legend=top-left)

## 📄 License

Distributed under the **AGPL-3.0-or-later** License. See `LICENSE` for more information.

---

*Developed by [Midian Tekle Elfu](mailto:developer@midian.tekleelfu.de). Supported by the community.*
