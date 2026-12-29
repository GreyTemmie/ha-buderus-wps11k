# Installation and upgrades

[Overview](../README.md) · [Operation](operation.md)

## Before you start

- Confirm the model, program and heating circuit against the [compatibility table](../README.md#compatibility). This guide assumes a commissioned CAN connection.
- Create a Home Assistant backup and store a copy elsewhere. Record the current room setpoint.
- Open **Settings → System → Hardware → All hardware**. Find the USBtin and record its serial path. Prefer a stable device path when available.
- Give Home Assistant exclusive access to the adapter. Stop other serial monitoring programs.
- Choose one method below. If you have an existing installation, read the migration notes first.

## HACS

1. Open HACS and select **Custom repositories** from the menu.
2. Enter `https://github.com/GreyTemmie/ha-buderus-wps11k` and choose **Integration**.
3. Add the repository and download **Buderus WPS11K Heat Pump**.
4. Restart Home Assistant Core.

This project uses a custom repository. It does not require a default HACS listing.

## Manual installation

1. Download the [current source ZIP](https://github.com/GreyTemmie/ha-buderus-wps11k/archive/refs/heads/main.zip) and extract it on your computer.
2. Copy the full `custom_components/buderus_wps` directory into Home Assistant's `/config/custom_components/` directory.
3. Check that the following paths exist. The second directory named `buderus_wps` contains the bundled protocol library.

   ```text
   /config/custom_components/buderus_wps/manifest.json
   /config/custom_components/buderus_wps/wps11k.bin
   /config/custom_components/buderus_wps/buderus_wps/__init__.py
   ```

4. Restart Home Assistant Core.

## First configuration

Go to **Settings → Devices & services → Add integration** and select **Buderus WPS11K Heat Pump**. Enter the serial path and submit. The connection test reads the table signature. No pump setting changes during installation.

The default polling interval is 60 seconds. In the integration options, enter optional parameter names or indices separated by commas. Extra requests increase polling time. Start with the defaults.

## Upgrading and rollback

The integration and the [optional dashboard card](dashboard.md) have separate installation paths. A HACS integration update does not replace a manually installed card in `www`. If you already run 1.3.0, the changes in 1.3.1 affect the card, documentation and version labels. The controller profile and CAN commands are unchanged.

The local 1.2 package and this edition share the `buderus_wps` domain. Keep your configuration entry and existing entity IDs. Default labels are in English. Custom names and previously saved entity IDs may retain earlier wording. The integration does not delete obsolete entries.

If another repository manages the same domain in HACS, prevent it from overwriting this edition. Keep a backup of the working directory outside `custom_components`. For manual upgrades, move the old directory out before copying the new one. Do not merge directories. Restart Core once the new files are in place.

To roll back, first restore your desired setpoint using the controller. Restore the previous component folder or Home Assistant backup and restart Core. The old local installer checks an earlier manifest version and cannot restore this GitHub edition. Software rollback does not change settings stored in the pump.
