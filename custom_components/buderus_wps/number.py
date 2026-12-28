"""Room setpoint for the first heating circuit."""
import asyncio
from homeassistant.components.number import NumberEntity, NumberDeviceClass, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN
from .entity import BuderusEntity
from .control import SetpointError, set_room_temperature, MIN, MAX


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RoomSetpoint(hass.data[DOMAIN][entry.entry_id]["coordinator"], entry)])


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities([RoomSetpoint(hass.data[DOMAIN]["coordinator"], None)])


class RoomSetpoint(BuderusEntity, NumberEntity):
    _attr_name = "Room temperature setpoint C1"
    _attr_icon = "mdi:home-thermometer"
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN / 10
    _attr_native_max_value = MAX / 10
    _attr_native_step = .1

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, "kamerinstelling_c1", entry)
        self._busy = False

    @property
    def native_value(self):
        data = self.coordinator.data
        return data.temperatures.get("room_base") if data else None

    @property
    def available(self):
        return super().available and self.native_value is not None

    async def async_set_native_value(self, value):
        c = self.coordinator
        if self._busy:
            raise HomeAssistantError("A setpoint change is already in progress.")
        self._busy = True
        try:
            async with c._lock:
                if not self.available or c._manually_disconnected or not c._client:
                    raise HomeAssistantError("No active connection to the heat pump.")
                job = c.hass.async_add_executor_job(set_room_temperature, c._client, c._adapter, value, self.native_value)
                try:
                    await asyncio.shield(job)
                except asyncio.CancelledError:
                    await asyncio.gather(job, return_exceptions=True)
                    raise
                except SetpointError as exc:
                    raise HomeAssistantError(str(exc)) from exc
        finally:
            self._busy = False
            if c._connected:
                await c.async_request_refresh()
