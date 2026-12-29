"""Verified WPS11K controls. All temperatures on the CAN side use tenths."""
import asyncio
import logging
import time

from homeassistant.components.number import NumberEntity, NumberDeviceClass, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .entity import BuderusEntity
from .control import MAX, MIN, SetpointError, set_boost, set_room_temperature, to_tenths

_LOGGER = logging.getLogger(__name__)


def controls(coordinator, entry):
    return [RoomSetpoint(coordinator, entry), BoostDuration(coordinator, entry)]


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(controls(hass.data[DOMAIN][entry.entry_id]["coordinator"], entry))


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities(controls(hass.data[DOMAIN]["coordinator"], None))


class Control(BuderusEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    @property
    def readings(self):
        return self.coordinator.data.temperatures if self.coordinator.data else {}

    @property
    def available(self):
        c = self.coordinator
        return (super().available and not c._manually_disconnected
                and c._client is not None and self.native_value is not None)

    async def execute(self, fn, *args):
        c = self.coordinator
        job = c.hass.async_add_executor_job(fn, c._client, c._adapter, *args)
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            await asyncio.gather(job, return_exceptions=True)
            raise
        except Exception as exc:
            raise HomeAssistantError(str(exc)) from exc


class RoomSetpoint(Control):
    _attr_name = "Room temperature setpoint C1"
    _attr_icon = "mdi:home-thermometer"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = .3

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, "kamerinstelling_c1", entry)
        self.goal = self.expected = self.timer = self.error = None
        self.session = None
        self.removed = False

    @property
    def native_value(self):
        return self.readings.get("room_base")

    @property
    def native_min_value(self):
        return (MIN + (round((self.native_value or 16) * 10) - MIN) % 3) / 10

    @property
    def native_max_value(self):
        return (MAX - (MAX - round(self.native_min_value * 10)) % 3) / 10

    @property
    def extra_state_attributes(self):
        return {**super().extra_state_attributes,
                "requested_celsius": None if self.goal is None else self.goal / 10,
                "confirmed_celsius": self.native_value,
                "step_error": self.error,
                **{k: self.readings.get(k) for k in ("outdoor", "gt5", "supply", "dhw", "dhw_target")}}

    def clear(self):
        if self.timer:
            self.timer.cancel()
        self.timer = self.goal = self.expected = self.session = None

    async def async_will_remove_from_hass(self):
        self.removed = True
        self.clear()
        await super().async_will_remove_from_hass()

    def schedule(self):
        wait = max(0, self.session._next_change - time.monotonic())
        self.timer = asyncio.get_running_loop().call_later(wait, self.wake)

    def wake(self):
        self.timer = None
        self.coordinator.hass.async_create_task(self.resume())

    async def resume(self):
        async with self.coordinator._lock:
            if self.goal is not None and self.timer is None:
                try:
                    await self.advance()
                except HomeAssistantError as exc:
                    _LOGGER.error("Room adjustment stopped: %s", exc)

    async def async_set_native_value(self, value):
        c = self.coordinator
        cancel_pending = self.goal is not None and value == self.native_value
        async with c._lock:
            if self.removed or not self.available:
                raise HomeAssistantError("No active connection to the heat pump.")
            try:
                wanted = to_tenths(value)
                base = to_tenths(self.native_value)
            except SetpointError as exc:
                raise HomeAssistantError(str(exc)) from exc
            if (wanted - base) % 3:
                raise HomeAssistantError(f"Choose increments of 0.3 °C from {base/10:.1f} °C.")
            self.clear()
            self.error = None
            if wanted != base and not cancel_pending:
                self.goal, self.expected, self.session = wanted, base, c._adapter
                await self.advance()
            else:
                c.async_update_listeners()

    async def advance(self):
        c = self.coordinator
        try:
            if (self.removed or not self.available or c._adapter is not self.session
                    or self.native_value != self.expected / 10):
                raise HomeAssistantError("Connection or base changed. Check the controller.")
            if time.monotonic() < getattr(self.session, "_next_change", 0):
                self.schedule()
                return
            step = self.expected + (3 if self.goal > self.expected else -3)
            await self.execute(set_room_temperature, step / 10, self.expected / 10)
            if self.removed or self.session is not c._adapter or c._manually_disconnected:
                self.clear()
                return
            self.readings.update(room_base=step / 10, room_target=step / 10)
            self.expected = step
            if self.goal == step:
                self.clear()
            else:
                self.schedule()
        except (HomeAssistantError, asyncio.CancelledError) as exc:
            self.error = str(exc) or "Cancelled"
            self.clear()
            raise
        finally:
            if not self.removed:
                c.async_update_listeners()


class BoostDuration(Control):
    _attr_name = "Hot water boost duration"
    _attr_icon = "mdi:water-boiler"
    _attr_native_unit_of_measurement = "h"
    _attr_native_min_value = 0
    _attr_native_max_value = 3
    _attr_native_step = 1

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, "boost_duration", entry)

    @property
    def native_value(self):
        return self.readings.get("boost_hours")

    @property
    def extra_state_attributes(self):
        return {**super().extra_state_attributes,
                "boost_target_celsius": self.readings.get("boost_stop"),
                "boost_request": self.readings.get("boost_request")}

    async def async_set_native_value(self, value):
        c = self.coordinator
        async with c._lock:
            if not self.available or isinstance(value, bool) or value not in (0, 1, 2, 3):
                raise HomeAssistantError("Check the connection and select 0–3 hours.")
            await self.execute(set_boost, int(value), self.native_value, self.readings.get("boost_stop"))
            self.readings["boost_hours"] = int(value)
            self.readings.pop("boost_request", None)
            c.async_update_listeners()
        await c.async_request_refresh()
