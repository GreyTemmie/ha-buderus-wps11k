# Buderus WPS11K for Home Assistant

[![Tests](https://github.com/GreyTemmie/ha-buderus-wps11k/actions/workflows/test.yml/badge.svg)](https://github.com/GreyTemmie/ha-buderus-wps11k/actions/workflows/test.yml)
[![HACS custom repository](https://img.shields.io/badge/HACS-custom-41BDF5)](https://www.hacs.xyz/docs/faq/custom_repositories/)
[![License](https://img.shields.io/badge/license-MIT-26765B)](LICENSE)

Monitor a Buderus Logatherm WPS11K, adjust room temperature and boost hot water locally over CAN. This project grew out of bringing a 16-year-old heat pump into Home Assistant.

**Original project:** [Buderus WPS Heat Pump by Rein Lemmens (@reinlemmens) and contributors](https://github.com/reinlemmens/buderus-wps-ha). This independent adaptation adds a fixed WPS11K parameter profile and bounded room setpoint control. See [credits and provenance](NOTICE.md).

[Installation](docs/installation.md) · [Dashboard](docs/dashboard.md) · [Controls and troubleshooting](docs/operation.md) · [Release notes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## Buderus Heatpump dashboard

The optional card follows your Home Assistant light or dark theme. Select a room target, review it and press **Apply**. The card shows the confirmed setpoint while the integration works through each 0.3 °C step. Choose a one-, two- or three-hour hot water boost or stop an existing boost.

[Card source](dashboard/wps11k-card.js) · [Setup and YAML](docs/dashboard.md) · [Download source ZIP](https://github.com/GreyTemmie/ha-buderus-wps11k/archive/refs/heads/main.zip)

Room control and hot water boost have been tested on one physical WPS11K. The automatic theme was also tested in Home Assistant. Check the profile below before using this edition with another controller.

## Compatibility

| Component | Expected configuration |
| --- | --- |
| Heat pump | Buderus Logatherm WPS11K, program 1.10.0, single heating circuit |
| Room sensor | HRC2 connected, dial at zero for setpoint changes |
| Interface | USBtin serial CAN adapter, 125 kbit/s, accessible to Home Assistant |
| Controller table | 1,341 parameters, signature `0000D548053D01` |
| Integration domain | `buderus_wps` |

> [!IMPORTANT]
> The profile comes from one installation. A matching model name or table signature alone cannot establish compatibility. Verify readings against your controller before changing a setting. Do not run this edition and the original integration together. They share the same Home Assistant domain.

## Features

The default configuration creates 29 entities.

| Entities | What they provide |
| --- | --- |
| 24 sensors | Temperatures, heating curve, hot water thresholds, C1 correction, two HRC2 diagnostic signals and temperature differences |
| 2 binary sensors | Compressor and hot water charging pump state |
| 2 numbers | Room temperature setpoint C1 and hot water boost duration |
| 1 switch | Local USB connection |

You can also monitor individual parameters and use the read-only actions `buderus_wps.list_parameters` and `buderus_wps.read_parameter`. The compact [dashboard card](docs/dashboard.md) lets you queue 0.3 °C room changes and request a timed hot water boost. Only the C1 base setpoint and extra hot water duration can be written.

## Quick start

1. Back up Home Assistant and check the [installation requirements](docs/installation.md).
2. In HACS, add `https://github.com/GreyTemmie/ha-buderus-wps11k` as a custom **Integration** repository. Download it and restart Home Assistant Core.
3. For a first installation, go to **Settings → Devices & services → Add integration** and search for **Buderus WPS11K Heat Pump**. Enter the actual serial path, for example `/dev/ttyACM0`.
4. Verify GT2, GT3 and GT5 against the controller. Read the [setpoint checks](docs/operation.md) before testing a change.
5. Optionally install the [dashboard card](docs/dashboard.md). Update its JavaScript file separately from the integration.

Already running the WPS11K adaptation? Keep your existing configuration entry. See [upgrading and rollback](docs/installation.md#upgrading-and-rollback).

## Support

Use [this repository's issue tracker](https://github.com/GreyTemmie/ha-buderus-wps11k/issues) for this edition. Include your program version, the integration version, expected behavior and redacted logs. Please direct issues specific to this fork here so the original project can focus on its own supported configurations.
