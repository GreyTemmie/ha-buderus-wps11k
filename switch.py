"""Switches for Buderus WPS Heat Pump."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, ICON_ENERGY_BLOCK, ICON_USB
from .coordinator import BuderusCoordinator
from .entity import BuderusEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up switch platform from config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator: BuderusCoordinator = data["coordinator"]

    async_add_entities(
        [
            BuderusUSBConnectionSwitch(coordinator, entry),
        ]
    )


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict,
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict | None = None,
) -> None:
    """Set up the switch platform via YAML (legacy)."""
    if discovery_info is None:
        return

    coordinator: BuderusCoordinator = hass.data[DOMAIN]["coordinator"]

    async_add_entities([BuderusUSBConnectionSwitch(coordinator, None)])


class BuderusUSBConnectionSwitch(BuderusEntity, SwitchEntity):
    """Switch to control USB connection for CLI access.

    This switch allows developers to temporarily release the USB serial port
    so the CLI tool can access it for debugging. When toggled OFF, the
    integration disconnects from the USB port. When toggled ON, it reconnects.
    """

    _attr_name = "USB-verbinding"
    _attr_icon = ICON_USB

    def __init__(
        self,
        coordinator: BuderusCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the USB connection switch."""
        super().__init__(coordinator, "usb_connection", entry)

    @property
    def is_on(self) -> bool:
        """Return True if USB is connected.

        Returns False if manually disconnected (released for CLI access).
        """
        return not self.coordinator._manually_disconnected

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Release USB port for CLI access.

        Sets the manual disconnect flag and disconnects from the USB serial port.
        This allows the CLI tool to open and use the port for debugging.
        The integration will continue showing last-known-good data (stale) while
        disconnected.
        """
        await self.coordinator.async_manual_disconnect()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Reconnect USB port.

        Clears the manual disconnect flag and attempts to reconnect to the
        USB serial port. If the port is still in use by the CLI tool, this
        will fail with a clear error message.

        Raises:
            HomeAssistantError: If USB port is still in use or connection fails
        """
        # Import exception types - try bundled path first (HA deployment),
        # then fall back to main package (development/testing)
        from .buderus_wps.exceptions import (
            DeviceInitializationError,
            DeviceNotFoundError,
            DevicePermissionError,
        )

        try:
            await self.coordinator.async_manual_connect()
        except (
            DeviceNotFoundError,
            DevicePermissionError,
            DeviceInitializationError,
        ) as err:
            _LOGGER.warning("Verbinding mislukt. Mogelijk is de poort bezet: %s", err)
            raise HomeAssistantError(f"USB-poort in gebruik: {err}") from err
