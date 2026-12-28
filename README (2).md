# Buderus WPS11K for Home Assistant

[![Offline tests](https://github.com/GreyTemmie/ha-buderus-wps11k/actions/workflows/test.yml/badge.svg)](https://github.com/GreyTemmie/ha-buderus-wps11k/actions/workflows/test.yml)

Local USBtin integration for a **Buderus Logatherm WPS11K with one heating circuit**.
This edition uses Dutch entity names and controls. It preserves the `buderus_wps` domain and entity keys of the local WPS11K 1.2 installation.
See [Nederlandse installatiehandleiding](INSTALLATIE.md) and [Synology USB passthrough](extras/synology/README.md).

> **Compatibility is narrow.** Developed for program 1.10.0 and the supplied 1,341-entry parameter profile. Hardware with the same model name may have a different table. Verify your controller before enabling automations. Keep the HRC2 connected as the room sensor.

## Features

- Local 125 kbit/s CAN communication through a USBtin serial adapter.
- 28 default entities including outdoor, room, water and circuit temperatures, source and heat-pump temperature differences, compressor and cylinder loading pump status, USB connection and room setpoint.
- Optional extra parameter sensors and read-only actions `buderus_wps.read_parameter` and `buderus_wps.list_parameters`.
- One pump control, **Kamertemperatuur instellen C1**. The USB switch controls the local connection.
- Optional DSM task for a Synology-hosted Home Assistant VM. HACS does not install this task.

Hot-water boost, PV diversion, KNX emulation and compressor control are outside this release.
The underlying library contains additional routines which this integration does not expose as controls.

## Install

1. Back up Home Assistant. Only one integration may own `custom_components/buderus_wps`. Do not install the upstream repository alongside this fork.
2. Connect an already commissioned USBtin to the Home Assistant host or VM. Check the actual serial device in **Settings → System → Hardware**. Only one process should use the adapter.
3. Choose one installation method below. Restart Home Assistant Core.
4. For a first installation, select **Settings → Devices & services → Add integration → Buderus WPS11K-warmtepomp**. Enter the serial path, typically `/dev/ttyACM0`. Keep your existing entry when upgrading.
5. Check fresh GT2, GT3 and GT5 readings against the controller before testing the setpoint. If the adapter appears late, reload the config entry.

### HACS custom repository

After publishing this repository, open HACS → menu → Custom repositories. Add
`https://github.com/GreyTemmie/ha-buderus-wps11k` as **Integration** and download the integration.
Use a dedicated repository with `hacs.json` and `custom_components/` at the root. HACS installs only the component. This is a custom repository, not a default HACS listing.

### Manual or migration from the local 1.2 package

Copy the entire [custom_components/buderus_wps](custom_components/buderus_wps) folder including the nested Python package and `wps11k.bin` to `/config/custom_components/buderus_wps`.
When replacing an existing version, first move the old folder outside `custom_components`. Avoid merging older files.
Keep the existing setup if it already works and you only want a GitHub backup.
The old local `beheer.sh` checks the previous manifest string and cannot roll back the GitHub edition. Restore the saved folder and restart Core instead. Restoring software does not reset a pump setpoint.

## What a temperature change does

The number entity changes `ROOM_SETPOINT_BASE_TEMP` (286). It checks the table signature, a 64-byte section containing that record, and live base and effective target values (382).
The signature alone is not a unique device identifier. A different signature stops connection. A failed block comparison stops the temperature change.
The included profile has 54,590 bytes of parsed records. The controller reports a 54,600-byte list.

- Set the HRC2 dial to 0. If base and effective target differ, check the dial and heating schedule.
- Software limits are 16–24 °C in 0.1 °C steps, at most 2 °C per change, with 30 seconds between writes on the connection.
- A manual request sends at most one temperature write followed by up to three readbacks. No periodic writes or write retries.
- If confirmation fails, check the controller before trying again. An unconfirmed change may already have taken effect.
- Two raw HRC2 signals are shown for diagnostics. Their interpretation is unverified. A missing signal may show as unknown.

## Development

From a clean checkout with Python 3.13 and a POSIX shell, run

```sh
python -m pip install PyYAML pyserial
python -m compileall -q custom_components
python tests/smoke.py
sh tests/synology.sh
```

Tests use simulated CAN responses, Home Assistant stubs and a mock virsh. They do not connect to a pump.
Report problems via [Issues](https://github.com/GreyTemmie/ha-buderus-wps11k/issues). Include the controller program version, integration version and sanitized error. Remove device identifiers, addresses and secrets.

## Credits

Based on [reinlemmens/buderus-wps-ha](https://github.com/reinlemmens/buderus-wps-ha) and its bundled Python library. See [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE). Independent community project.
