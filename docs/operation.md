# Operation and troubleshooting

[Overview](../README.md) · [Installation](installation.md)

## Confirm the measurements

After the first successful poll, compare **GT2 Outdoor temperature**, **GT3 Hot water temperature** and **GT5 Room temperature** with the controller. GT8 and GT9 measure heat pump supply and return. GT10 and GT11 measure brine inlet and outlet.

Room setpoint correction C1 is the effective setpoint minus the base setpoint. A difference of 1 K equals a temperature change of 1 °C. Both the room controller and a schedule can affect the difference. The two HRC2 signals are diagnostic values with unverified meaning. They may be unknown.

## Change the room setpoint

1. Set the HRC2 dial to zero and wait for a fresh poll. Check that the base and effective C1 setpoints agree.
2. Record the starting value. Under **Controls**, change **Room temperature setpoint C1** by a small amount, for example from 20.0 °C to 20.3 °C.
3. Wait a full polling interval. Confirm the new base and effective values and check the physical controller. Restore the starting value if you were only testing.

| Software limit | Value |
| --- | --- |
| Allowed range | 16.0–24.0 °C |
| Step | 0.3 °C relative to the confirmed base |
| Final target | Any reachable value in the range |
| Minimum interval | 30 seconds per connection |

Before a change, the integration verifies the controller signature, checks a 64-byte slice of the parameter table containing index 286 and reads the current base and effective values. It rejects a stale base value or an active correction. It sends at most one write per step to `ROOM_SETPOINT_BASE_TEMP` (286) and checks that value and `ROOM_SETPOINT_TEMP` (382) up to three times.

> [!WARNING]
> An unconfirmed write may have reached the pump. Check the physical controller and fresh readings before issuing another command. The integration does not repeat the write automatically.

See the [compact controls](dashboard.md) for queued changes, cancellation, boost operation and commissioning checks.

## Troubleshooting

| Symptom | Next step |
| --- | --- |
| USB device missing | Check the serial path in Home Assistant and reload the integration once the adapter is available. |
| Port busy or Errno 11 | Close other serial tools and check for duplicate configuration entries. |
| Table mismatch | Stop control attempts. Check firmware and the parameter profile. Keep the validation checks in place. |
| Correction is active | Check the HRC2 dial and the heating schedule. Wait for the next poll. |
| Old entity names | Check for saved custom names in the entity settings. Retain the entity ID if automations reference it. |

The supplied binary contains 54,590 bytes of parsed records. The controller advertises 54,600 bytes. The profile hash and record count are checked when the integration builds the registry.
