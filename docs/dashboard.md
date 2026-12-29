# Buderus Heatpump dashboard

[Installation](installation.md) · [Operation](operation.md)

The heading reads **Buderus Heatpump**. The card inherits Home Assistant theme colors and uses the two number entities already provided by this integration.

## Update an existing card

Replace `/config/www/wps11k-card.js` with the [current file](../dashboard/wps11k-card.js). In **Settings → Dashboards → ⋮ → Resources**, edit the existing module URL to `/local/wps11k-card.js?v=1.3.1`. Reload the browser with Ctrl+F5 or reopen the mobile app. Keep your existing card YAML and entity IDs.

If you installed the themed card with the **Buderus Heatpump** heading and resource suffix `1.3.0-3`, you already have this JavaScript file.

## Add the card

1. Install the matching integration from this repository and restart Home Assistant. Keep the existing configuration entry.
2. Copy [wps11k-card.js](../dashboard/wps11k-card.js) into `/config/www/wps11k-card.js`. Create the folder if needed and restart Home Assistant if this is your first local resource. Update this file separately when updating the integration.
3. In advanced mode, open **Settings → Dashboards → ⋮ → Resources**. Add `/local/wps11k-card.js?v=1.3.1` as a JavaScript module and reload the browser.
4. Find **Room temperature setpoint C1** and **Hot water boost duration** under the same Heat Pump device. Check their entity IDs, particularly after migrating an existing installation. Use Celsius for the room entity.
5. Edit a dashboard, add a **Manual** card and replace the example IDs with your own.

```yaml
type: custom:wps11k-card
room: number.heat_pump_room_temperature_setpoint_c1
boost: number.heat_pump_hot_water_boost_duration
```

In the full dashboard editor, put the card inside the desired view. For example, this is a complete **new** dashboard. To keep an existing dashboard, insert only the list item starting with `- type: custom:wps11k-card` under its `cards:` key.

```yaml
title: Heating
views:
  - title: Home
    path: home
    cards:
      - type: custom:wps11k-card
        room: number.heat_pump_room_temperature_setpoint_c1
        boost: number.heat_pump_hot_water_boost_duration
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Card missing | Check the YAML indentation and verify that the module URL opens the JavaScript file. |
| Buttons unresponsive or old colors | Remove duplicate resource registrations, check the URL version and reload. Press **+** and then **Discard** to test without sending a command. |
| Room unavailable | Confirm that the room entity uses °C and provides `confirmed_celsius`. |
| Boost unavailable | Check that the duration entity provides `boost_target_celsius` and `boost_request`. Check the pump settings below. |

## Room temperature

Keep the HRC2 dial at zero. Use **+** and **−** to select a final target. **Apply** submits it once. **Discard** removes an unsaved edit. The confirmed setting comes from the pump. The room measurement is GT5.

Starting at 20.0 °C, four taps and **Apply** request 21.2 °C. The first step to 20.3 °C is sent as soon as the connection permits, followed by 20.6, 20.9 and 21.2 °C at least 30 seconds apart. Polling and verification may extend the interval. From this starting value 21.0 °C is unreachable. The integration rejects off-step targets without rounding. The same rules apply to automations using `number.set_value`.

Apply another target to replace the remaining steps. **Cancel remaining steps** keeps the last confirmed value. A write already in progress may complete. A changed base, active correction, lost connection or failed verification stops the sequence. Pending steps are discarded on reload or restart. Check the physical controller before resuming. No rollback is sent.

## Extra hot water

Before first use, compare the boost target and duration with the controller. Check that the normal duration is zero. Test a one-hour request while present, verify Extra hot water on the controller, then use **Stop boost** and verify cancellation there. If either check fails, use the physical controller and leave automations disabled.

- The card offers 1, 2 or 3 hours and confirms starts. The number entity also accepts these values directly and 0 to request cancellation.
- Only extra hot water duration (339) is written. Starts require an idle request, a zero duration and an unchanged stop setting of 50–60 °C. The normal target, boost stop temperature and disinfection schedule are left alone.
- The display distinguishes duration readback from a reported boost request. Duration is not a countdown. A successful write confirms the duration field only. OEM timer behaviour and cancellation need verification on your controller.
- Boost can use auxiliary electric heat. Check the [Buderus instructions](https://www.manualslib.de/manual/104910/Buderus-Logatherm-Wps-6-11-K.html?page=70) before using it with solar automation. Hot water can scald.
