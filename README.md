![ShowPilot icon](https://raw.githubusercontent.com/ShowPilotFPP/showpilot-ha/main/custom_components/showpilot/brand/icon.png)

# ShowPilot for Home Assistant

Connects [ShowPilot](https://github.com/ShowPilotFPP/ShowPilot) to Home Assistant: see what your light show is doing, start automations from it, and change the viewer page from an automation.

- **Live.** ShowPilot tells Home Assistant about a change within about a second.
- **No MQTT.** Home Assistant talks straight to ShowPilot.
- **Its own key.** It can read the show's status and change the live viewer page, and nothing else. You can delete the key in ShowPilot at any time.

> **Beta.** Needs ShowPilot **0.33.288-beta.22** or newer, which is on ShowPilot's beta channel for now.

## Install

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ShowPilotFPP&repository=showpilot-ha&category=integration)

Click the button, then **Download**, and restart Home Assistant.

Or add it by hand: in HACS, open the ⋮ menu → **Custom repositories**, add `https://github.com/ShowPilotFPP/showpilot-ha` with type **Integration**, download **ShowPilot**, and restart Home Assistant.

### Without HACS

Copy `custom_components/showpilot` into the `custom_components` folder of your Home Assistant configuration and restart.

## Connect

1. In ShowPilot, open **Settings → Home Assistant** and press **Make a key**. Keep the page open.
2. In Home Assistant, go to **Settings → Devices & services → Add integration → ShowPilot**.
3. Enter the address and the key from the ShowPilot page.

If Home Assistant and ShowPilot are on the same network, use ShowPilot's local address (for example `http://192.0.2.10:3100`), so it keeps working when your internet is down.

If the address changes later, use **Reconfigure** on the integration. Your entities and automations stay.

## What you get

| Entity | What it shows |
|---|---|
| **Viewer page** (dropdown) | All your ShowPilot templates. Picking one makes it live, like **Set Active** in ShowPilot; pages people have open switch to it. |
| **Playing** | On while a song plays |
| **Now playing**, **Up next** | Song titles, with the artist, length and sequence name as attributes |
| **Viewer mode** | Voting, Jukebox, Race, Listen only or Off |
| **Viewers**, **Listeners** | People on the viewer page, and phones playing the show audio |
| **Requests waiting**, **Votes this round** | |
| **Show player** | Whether FPP is connected to ShowPilot |

### Triggers

In an automation, choose **Device → ShowPilot**:

| Trigger | When |
|---|---|
| **Show started** | A song starts after nothing was playing |
| **Show stopped** | Nothing has played for 15 seconds |
| **A song started** | Every new song |
| **A viewer requested a song** | Every jukebox request |
| **Viewer page changed** | Another template went live, whoever changed it |
| **Show player connected** / **disconnected** | |

Templates can use the details: `{{ trigger.event.data.title }}` is the song's title, also with `artist` and `sequence`.

Pre-show music counts as a show too, because ShowPilot sees it as songs playing. For the main show only, use **A song started** and check the title.

## Examples

**A "cancelled" page when it's windy.** Use your own weather sensor and template name.

```yaml
alias: Show cancelled for wind
triggers:
  - trigger: numeric_state
    entity_id: sensor.wind_gust
    above: 35
    for: "00:05:00"
actions:
  - action: select.select_option
    target:
      entity_id: select.showpilot_viewer_page
    data:
      option: Cancelled Tonight
```

**A "back shortly" page while the show player is offline, and back again.**

```yaml
alias: Show player offline page
triggers:
  - trigger: state
    entity_id: binary_sensor.showpilot_show_player
    to: "off"
    for: "00:02:00"
    id: "off"
  - trigger: state
    entity_id: binary_sensor.showpilot_show_player
    from: "off"
    to: "on"
    id: "on"
actions:
  - action: select.select_option
    target:
      entity_id: select.showpilot_viewer_page
    data:
      option: "{{ 'Back Shortly' if trigger.id == 'off' else 'Christmas' }}"
```

**Porch lights off while the show runs.** Make an automation with the **Show started** device trigger that turns them off, and one with **Show stopped** that turns them on.

ShowPilot's own Scheduled Switches also change the viewer page. Whichever changed it last wins; ShowPilot's server log says what made each change.

## Trouble?

- **"Something answered there, but not a ShowPilot that works with Home Assistant"**: check the address and port, and that ShowPilot is new enough (see the top).
- **"ShowPilot needs a new key"**: the key was deleted, or ShowPilot moved to another machine. Make a new one in **Settings → Home Assistant**.
- For a bug report, use **Download diagnostics** on the integration. It leaves out your key, address and show name. Open an [issue](https://github.com/ShowPilotFPP/showpilot-ha/issues) with it.

## For developers

```
pip install -r requirements_test.txt
python -m pytest -q
```

`tests/test_real_showpilot.py` runs against a real ShowPilot when `SHOWPILOT_URL`, `SHOWPILOT_KEY` and `SHOWPILOT_TOKEN` are set.

---

Home Assistant is a trademark of the Open Home Foundation. This is a community integration, not made or endorsed by them.
