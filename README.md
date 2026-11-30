<p align="center">
  <!-- Plain <img> with an absolute URL: the HACS/Marketplace README renderer
       doesn't support <picture>/<source>, and relative paths only resolve on
       GitHub. -->
  <img alt="SMART tag" src="https://raw.githubusercontent.com/sNNNeaker/homeassistant-smart-tag/main/custom_components/smart_tag/brand/logo%402x.png" width="420">
</p>

# SMART tag Home Assistant Integration

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]

_Integration for the [SMART tag parent portal](https://parent.smart-tag.net) (school bus tracking)._

**Unofficial:** this project is not affiliated with or endorsed by SMART tag. It is a fork of [grimsteel/homeassistant-smart-tag](https://github.com/grimsteel/homeassistant-smart-tag); credit for the original API client and idea goes to grimsteel.

## Entities

One config entry per parent account. For every student linked to the account a device is created with:

Entity | Description
-- | --
On bus (`binary_sensor`) | Whether the student is currently on a bus.
Bus status (`sensor`) | `on_bus`, `dropped_off` or `no_ride_today`. Attributes describe the latest ride: `bus`, `route`, `driver`, `shift`, `boarded_at`, `boarded_latitude`, `boarded_longitude`, `dropped_off_at`, `dropped_off_latitude`, `dropped_off_longitude`.
Bus next pickup (`sensor`) | Next scheduled morning pickup at the home stop (timestamp), from the student's routes in the portal. On delayed-start days (option) the later morning route is used. School holidays are not known to the integration. Attributes: `route`, `delayed_start`, `dropoff_at_school`, `pm_pickup`, `pm_dropoff`.
School bus (`device_tracker`) | Live GPS position of the bus the student is riding (unknown when no bus is active), with the student's photo as picture. The API only knows the bus once the student has scanned on, so there is no position before boarding. Attributes: `speed_mph`, `heading`, `direction`, `gps_time`, `bus`, `route`, `home_stop`.
Bus distance to stop (`sensor`) | Distance from the bus to the student's assigned home stop (shown in km or miles per your unit system); unknown when no live data.
Bus approaching (`binary_sensor`) | On when a student is on an afternoon (PM) ride and the bus is within the approach distance of the home stop. Morning rides start at the home stop, so they never trigger it.
Photo (`image`) | The student's photo from the portal, checked once a day; unknown if the portal has none. The school bus tracker uses it as its picture, so the map marker shows the student.

Live position is polled every 10 seconds, only while a student is on the bus.

## Options

Polling is adaptive: every minute inside a ride window or while a student is on the bus, otherwise at most every 30 minutes (and in time for the next window). Configure under the integration's options:

- Morning start / end (default 06:30 - 08:45)
- Afternoon start / end (default 14:30 - 17:00)
- Weekdays only (default on)
- Delayed-start days (default none): weekdays on which the later morning route runs
- Approach distance (default 1.5 km; shown in km or miles per your unit system)

## Photo source

By default the student's photo comes from the portal. To show a different picture instead, pick any `image` entity as the photo source: Settings → Devices & services → SMART tag → Configure → Photo sources (one form, one field per student, labelled with the device name; students whose device is disabled are not listed). Leave the field empty to use the portal photo again.

The student's Photo entity then serves the picked entity's picture and shows it in the `photo_source` attribute. Everything that uses the photo follows, including the picture of the school bus tracker (the map marker). Chains across entities are followed; a source that loops back to itself is ignored with one warning in the log.

## Installation

SMART tag is in the HACS community catalog, so you can find it by name; no custom repository is needed.

### Via the Marketplace (Home Assistant 2026.11 and newer)

From 2026.11 HACS is built into Home Assistant as the **Marketplace** (Settings → Marketplace).

1. Search for **SMART tag** and download it. Catalog entries install from the release asset, so no GitHub connection is needed, and no restart is needed on first install.
2. Settings → Devices & services → Add integration → **SMART tag**, or use
   [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=smart_tag)

Updates show up under Settings → Updates; installing an update needs a restart, which the Marketplace offers via a repair.

### Via HACS (Home Assistant 2026.10 and older)

1. In HACS, search for **SMART tag** and download it.
2. Restart Home Assistant.
3. Settings → Devices & services → Add integration → **SMART tag**.

If you added this repository as a custom repository before it joined the catalog, that keeps working; you can remove the custom entry (HACS ⋮ menu → Custom repositories) without uninstalling.

### Manual

Copy `custom_components/smart_tag/` to `config/custom_components/smart_tag/`, restart Home Assistant, then add the integration as above.

### Setup

Log in with your parent portal email and password. The password is not stored, only the session tokens.

## Roadmap

Planned or under consideration, no promises:

- Timestamp sensors for boarding and drop-off times.
- Event entities (`boarded`, `dropped_off`) for automations.
- Ride windows from a school calendar or learned from ride history; skip holidays.
- Diagnostics download, tests.

## License

GPL-3.0, see [LICENSE](LICENSE).

[commits-shield]: https://img.shields.io/github/commit-activity/y/sNNNeaker/homeassistant-smart-tag.svg?style=for-the-badge
[commits]: https://github.com/sNNNeaker/homeassistant-smart-tag/commits/main

[releases-shield]: https://img.shields.io/github/release/sNNNeaker/homeassistant-smart-tag.svg?style=for-the-badge
[releases]: https://github.com/sNNNeaker/homeassistant-smart-tag/releases
