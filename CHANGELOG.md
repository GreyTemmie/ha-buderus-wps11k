# Changelog

## 1.3.1

- Use the **Buderus Heatpump** card title and follow Home Assistant light and dark themes.
- Include the button click fix and test actual button event dispatch in the offline dashboard suite.
- Add [card upgrade instructions](docs/dashboard.md), a complete dashboard example and troubleshooting tips.
- Preserve the WPS11K profile, entity IDs, C1 timing and hot water boost controls. The integration and dashboard file are installed separately.

## 1.3.0

- Add the optional compact dashboard and an extra hot water duration control.
- Accept reachable C1 targets and send verified 0.3 °C steps at least 30 seconds apart.
- Keep the existing room number ID and report the confirmed value separately from the requested target.

## 1.2.1

- Provide English setup, options, controls, sensor labels, actions, logs and errors.
- Preserve the integration domain, entity keys and WPS11K parameter profile.
- Limit the repository to the Home Assistant integration and its supporting documentation and tests.
- Add installation, migration and troubleshooting guides, contributor guidance and structured issue reporting.

## 1.2.0

- Package the local WPS11K 1.2 edition for Home Assistant and HACS.
- Include bounded C1 setpoint control, profile verification and offline tests.
