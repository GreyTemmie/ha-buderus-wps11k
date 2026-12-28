"""Kamertemperatuur van het eerste verwarmingscircuit."""
import asyncio
from homeassistant.components.number import NumberEntity, NumberDeviceClass, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN
from .entity import BuderusEntity
from .regeling import Instelfout, instellen, MIN, MAX


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Kamertemperatuur(hass.data[DOMAIN][entry.entry_id]["coordinator"], entry)])


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities([Kamertemperatuur(hass.data[DOMAIN]["coordinator"], None)])


class Kamertemperatuur(BuderusEntity, NumberEntity):
    _attr_name = "Kamertemperatuur instellen C1"
    _attr_icon = "mdi:home-thermometer"
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN / 10
    _attr_native_max_value = MAX / 10
    _attr_native_step = .1

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, "kamerinstelling_c1", entry)
        self._bezig = False

    @property
    def native_value(self):
        data = self.coordinator.data
        return data.temperatures.get("room_base") if data else None

    @property
    def available(self):
        return super().available and self.native_value is not None

    async def async_set_native_value(self, value):
        c = self.coordinator
        if self._bezig:
            raise HomeAssistantError("Er loopt al een wijziging.")
        self._bezig = True
        try:
            async with c._lock:
                if not self.available or c._manually_disconnected or not c._client:
                    raise HomeAssistantError("Geen actuele verbinding met de warmtepomp.")
                job = c.hass.async_add_executor_job(instellen, c._client, c._adapter, value, self.native_value)
                try:
                    await asyncio.shield(job)
                except asyncio.CancelledError:
                    await asyncio.gather(job, return_exceptions=True)
                    raise
                except Instelfout as exc:
                    raise HomeAssistantError(str(exc)) from exc
        finally:
            self._bezig = False
            if c._connected:
                await c.async_request_refresh()
