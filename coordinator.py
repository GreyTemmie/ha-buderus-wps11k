"""DataUpdateCoordinator for Buderus WPS Heat Pump."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    BACKOFF_INITIAL,
    BACKOFF_MAX,
    DOMAIN,
    SENSOR_BRINE_IN,
    SENSOR_BRINE_OUT,
    SENSOR_DHW,
    SENSOR_OUTDOOR,
    SENSOR_RETURN,
    SENSOR_ROOM_C1,
    SENSOR_ROOM_C2,
    SENSOR_ROOM_C3,
    SENSOR_ROOM_C4,
    SENSOR_SETPOINT_C1,
    SENSOR_SETPOINT_C2,
    SENSOR_SETPOINT_C3,
    SENSOR_SETPOINT_C4,
    SENSOR_SUPPLY,
)

# Timeout for acquiring the coordinator lock
LOCK_ACQUIRE_TIMEOUT = 5.0
# Timeout for sync executor jobs (prevent indefinite hangs)
EXECUTOR_JOB_TIMEOUT = 10.0
# Hard timeout for one full update cycle (lock wait + broadcast collect + RTR
# reads). A cycle that exceeds this is treated as wedged, not slow: without it
# a hung serial read blocks _async_update_data forever and the coordinator
# never recovers (issue #10).
UPDATE_CYCLE_TIMEOUT = 60.0
# Consecutive update-cycle timeouts before the connection (and the lock, whose
# holder may be a hung executor thread) is forcibly torn down and rebuilt.
UPDATE_TIMEOUTS_BEFORE_RESET = 2
# Watchdog: force a teardown/rebuild when no update has succeeded for this
# many scan intervals, whatever the cause.
WATCHDOG_STALL_MULTIPLIER = 5

_LOGGER = logging.getLogger(__name__)


@dataclass
class BuderusData:
    """Data class for heat pump readings."""

    temperatures: dict[str, float | None]
    compressor_running: bool | None
    compressor_blocked: bool | None
    energy_blocked: bool | None
    dhw_active: bool | None
    g1_active: bool | None
    dhw_extra_duration: int | None  # Hours remaining (0-48), 0 = not active
    heating_season_mode: int | None  # 0=Winter, 1=Auto, 2=Off
    dhw_program_mode: int | None  # 0=Auto, 1=On, 2=Off
    heating_curve_offset: float | None  # Parallel offset in °C (-10.0 to +10.0)
    dhw_stop_temp: float | None  # DHW stop charging temperature (50.0-65.0°C)
    dhw_setpoint: float | None  # DHW setpoint temperature (40.0-70.0°C)
    compressor_state: int | None = None  # Raw compressor state (debug)
    compressor_frequency: int | None = None  # Hz (debug)
    dhw_timeprogram: int | None = (
        None  # 0=Always_On (Comfort), 1=Program_1, 2=Program_2
    )
    dhw_start_temp_comfort: float | None = (
        None  # GT3 start temp, Comfort mode (20.0-56.0°C)
    )
    dhw_start_temp_economy: float | None = (
        None  # GT3 start temp, Economy mode (20.0-56.0°C)
    )
    dhw_stop_temp_comfort: float | None = (
        None  # GT8 stop temp, Comfort mode (21.0-64.0°C)
    )
    dhw_stop_temp_economy: float | None = (
        None  # GT8 stop temp, Economy mode (21.0-64.0°C)
    )
    dhw_gt8_stop_temp: float | None = (
        None  # Active GT8 stop temp, idx 444 (read-only: no write bounds in FHEM)
    )
    dhw_gt8_stop_max_temp: float | None = (
        None  # GT8 stop ceiling, idx 440 (20.0-64.0°C), writable
    )

    parameter_results: dict[str, dict[str, Any]] = field(default_factory=dict)


class BuderusCoordinator(DataUpdateCoordinator[BuderusData]):
    """Coordinator for fetching data from Buderus WPS heat pump."""

    def __init__(
        self,
        hass: HomeAssistant,
        port: str,
        scan_interval: int,
        parameter_allowlist: list[str] | None = None,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.port = port
        self._adapter: Any = None
        self._client: Any = None
        self._registry: Any = None
        self._monitor: Any = None
        self._api: Any = None
        self.energy_blocking: Any = None
        self._lock = asyncio.Lock()
        self._connected = False
        self._parameter_allowlist = [
            item for item in (parameter_allowlist or []) if str(item).strip()
        ]
        # Exponential backoff for reconnection
        self._backoff_delay = BACKOFF_INITIAL
        self._reconnect_task: asyncio.Task[None] | None = None
        # Stall watchdog (issue #10)
        self._watchdog_task: asyncio.Task[None] | None = None
        self._consecutive_update_timeouts: int = 0
        self._watchdog_reference_time: float = time.time()
        # Last-known-good data caching for graceful degradation
        # Cache is retained indefinitely - stale data preferred over "Unknown"
        self._last_known_good_data: BuderusData | None = None
        self._last_successful_update: float | None = None  # Timestamp
        self._consecutive_failures: int = 0
        # Removed _stale_data_threshold - cache never expires per FR-011
        self._manually_disconnected: bool = (
            False  # Track intentional disconnect for CLI access
        )
        # DHW boost fallback: used when XDHW_TIME writes don't take on the device.
        self._dhw_boost_end_time: float | None = None
        self._dhw_boost_original_program_mode: int | None = None
        self._dhw_boost_task: asyncio.Task[None] | None = None

    @property
    def parameter_allowlist(self) -> list[str]:
        """Return configured parameter allowlist entries."""
        return list(self._parameter_allowlist)

    async def async_setup(self) -> bool:
        """Set up the connection to the heat pump."""
        try:
            await self.hass.async_add_executor_job(self._sync_connect)
            self._connected = True
            self._start_watchdog()
            return True
        except Exception as err:
            _LOGGER.error("Verbinding met warmtepomp mislukt: %s", err)
            return False

    async def async_shutdown(self) -> None:
        """Shut down the connection."""
        # Cancel any pending reconnection
        if self._reconnect_task is not None:
            self._reconnect_task.cancel()
            self._reconnect_task = None
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            self._watchdog_task = None
        if self._dhw_boost_task is not None:
            self._dhw_boost_task.cancel()
            self._dhw_boost_task = None
        if self._adapter is not None:
            await self.hass.async_add_executor_job(self._sync_disconnect)
            self._connected = False

    async def async_manual_disconnect(self) -> None:
        """Manually disconnect USB for CLI tool usage.

        Sets manual disconnect flag to prevent automatic reconnection.
        This allows the CLI tool to access the USB port.
        """
        self._manually_disconnected = True

        # Cancel any pending auto-reconnection
        if self._reconnect_task is not None:
            self._reconnect_task.cancel()
            self._reconnect_task = None

        # Disconnect if currently connected
        if self._adapter is not None:
            await self.hass.async_add_executor_job(self._sync_disconnect)
            self._connected = False

        _LOGGER.info("USB-poort handmatig vrijgegeven")

    async def async_manual_connect(self) -> None:
        """Manually reconnect USB after CLI tool usage.

        Clears manual disconnect flag and initiates connection.

        Raises:
            DeviceNotFoundError: If USB device not available (port in use by CLI)
            DevicePermissionError: If user lacks USB device permissions
            DeviceInitializationError: If device fails to initialize
        """
        self._manually_disconnected = False
        self._backoff_delay = BACKOFF_INITIAL  # Reset backoff on manual connect

        # Attempt immediate connection (bypass backoff)
        await self.hass.async_add_executor_job(self._sync_connect)
        self._connected = True
        self._start_watchdog()

        _LOGGER.info("USB-poort handmatig verbonden")

        # Trigger data refresh to update entities immediately
        await self.async_request_refresh()

    async def _handle_connection_failure(self) -> None:
        """Schedule reconnection with exponential backoff."""
        if self._reconnect_task is not None:
            return  # Already reconnecting

        self._reconnect_task = self.hass.async_create_background_task(
            self._reconnect_with_backoff(),
            "buderus_wps_reconnect",
        )

    def _classify_error(self, error: Exception) -> str:
        """Classify error as persistent, transient, or partial.

        Args:
            error: Exception that occurred during data fetch

        Returns:
            "persistent": Requires reconnection (device lost, multiple failures)
            "transient": Temporary issue, can use stale data
            "partial": Some data available, some failed (unused currently)
        """
        # Import exception types from buderus_wps to avoid module-level conflicts
        # with Python's built-in ConnectionError and TimeoutError
        try:
            from .buderus_wps.exceptions import (
                DeviceCommunicationError,
                DeviceDisconnectedError,
                DeviceNotFoundError,
                DevicePermissionError,
                ReadTimeoutError,
            )
            from .buderus_wps.exceptions import (
                TimeoutError as BuderusTimeoutError,
            )
        except ImportError:
            # If exceptions module not available, use conservative classification
            _LOGGER.debug(
                "Could not import buderus_wps.exceptions, using conservative error classification"
            )
            # Check consecutive failures - trigger reconnection after 3 failures
            if self._consecutive_failures >= 3:
                return "persistent"
            return "transient"

        # Persistent connection errors - device is gone or inaccessible
        if isinstance(
            error, (DeviceNotFoundError, DeviceDisconnectedError, DevicePermissionError)
        ):
            return "persistent"

        # Check if we've had multiple consecutive failures - likely persistent issue
        # Trigger reconnection after 3 failures (stale data still returned)
        if self._consecutive_failures >= 3:
            return "persistent"

        # Timeout errors are usually transient (CAN bus congestion, temporary USB glitch)
        if isinstance(error, (BuderusTimeoutError, ReadTimeoutError)):
            return "transient"

        # Communication errors might be transient (USB glitch) or persistent (disconnected)
        # Use consecutive failure count to decide
        if isinstance(error, DeviceCommunicationError):
            if self._consecutive_failures >= 2:
                return "persistent"
            return "transient"

        # OSError/IOError often indicate hardware issues
        if isinstance(error, (OSError, IOError)):
            # Serial port errors might be transient (USB glitch) or persistent
            # Use consecutive failure count to decide
            if self._consecutive_failures >= 2:
                return "persistent"
            return "transient"

        # Default: treat as transient on first occurrence, persistent after 3 failures
        # (triggers reconnection while still returning stale data)
        if self._consecutive_failures < 3:
            return "transient"
        return "persistent"

    async def _reconnect_with_backoff(self) -> None:
        """Attempt reconnection with exponential backoff."""
        while not self._connected:
            # CRITICAL: Don't auto-reconnect if manually disconnected
            if self._manually_disconnected:
                _LOGGER.debug("Skipping auto-reconnect - manual disconnect active")
                self._reconnect_task = None
                return  # Exit loop immediately

            _LOGGER.info(
                "Nieuwe verbindingspoging over %d seconden",
                self._backoff_delay,
            )
            await asyncio.sleep(self._backoff_delay)

            try:
                await self.hass.async_add_executor_job(self._sync_connect)
                self._connected = True
                self._backoff_delay = BACKOFF_INITIAL  # Reset on success
                _LOGGER.info("Verbinding met de warmtepomp hersteld")
                # Trigger a data refresh
                await self.async_request_refresh()
            except Exception as err:
                _LOGGER.warning("Opnieuw verbinden mislukt: %s", err)
                # Double the delay, but cap at max
                self._backoff_delay = min(self._backoff_delay * 2, BACKOFF_MAX)

        self._reconnect_task = None

    def _start_watchdog(self) -> None:
        """Start the stall watchdog if it is not already running."""
        # Cold-start reference: lets the stall check fire even when the very
        # first poll wedges and _last_successful_update never gets set.
        self._watchdog_reference_time = time.time()
        if self._watchdog_task is None:
            self._watchdog_task = self.hass.async_create_background_task(
                self._watchdog_loop(),
                "buderus_wps_watchdog",
            )

    async def _watchdog_loop(self) -> None:
        """Force a connection rebuild when updates stall for too long.

        Safety net for hangs the per-cycle timeout cannot classify on its
        own: if no update has succeeded for WATCHDOG_STALL_MULTIPLIER scan
        intervals while we still believe we are connected, the serial layer
        is assumed wedged and the connection is torn down and rebuilt.
        The loop must outlive its own failures: an exception escaping the
        body would silently end the stall protection for good.
        """
        while True:
            update_interval = getattr(self, "update_interval", None)
            interval = update_interval.total_seconds() if update_interval else 60.0
            await asyncio.sleep(interval)

            try:
                if self._manually_disconnected or not self._connected:
                    continue

                last_alive = (
                    self._last_successful_update or self._watchdog_reference_time
                )
                age = time.time() - last_alive
                if age > WATCHDOG_STALL_MULTIPLIER * interval:
                    _LOGGER.warning(
                        "Al %.0f s geen gegevens ontvangen "
                        "(grens %.0f s). Verbinding wordt hersteld",
                        age,
                        WATCHDOG_STALL_MULTIPLIER * interval,
                    )
                    await self._async_force_reconnect()
            except Exception:
                _LOGGER.exception("Verbindingscontrole mislukt. Volgende controle volgt automatisch")

    async def _async_force_reconnect(self) -> None:
        """Tear down a possibly-wedged connection and rebuild it.

        Replaces the coordinator lock outright so a stuck holder (a hung
        executor thread) cannot leak into the new session, force-closes the
        serial port (which makes blocked pyserial I/O in that thread error
        out), and schedules the normal reconnect-with-backoff loop.
        """
        self._connected = False
        self._consecutive_update_timeouts = 0
        # Fresh stall budget for the rebuilt session so the watchdog does not
        # re-trigger every interval while reconnection is still in progress.
        self._watchdog_reference_time = time.time()
        self._lock = asyncio.Lock()
        try:
            await asyncio.wait_for(
                self.hass.async_add_executor_job(self._sync_disconnect),
                timeout=EXECUTOR_JOB_TIMEOUT,
            )
        except Exception as err:
            _LOGGER.warning(
                "Verbinding verbreken mislukt. Opnieuw verbinden: %s", err
            )
        await self._handle_connection_failure()

    def _sync_connect(self) -> None:
        from .wps11k import connect
        self._sync_disconnect()
        self._registry, self._adapter, self._client = connect(self.port)
        _LOGGER.info("WPS11K-regeling met 1341 gecontroleerde indexen, USB %s", self.port)

    def _sync_disconnect(self) -> None:
        """Synchronous disconnect (runs in executor)."""
        if self._adapter:
            try:
                self._adapter.disconnect()
            except Exception as err:
                _LOGGER.warning("Fout bij het verbreken van de verbinding: %s", err)
            self._adapter = None
            self._client = None
            self._monitor = None
            self._api = None
            self.energy_blocking = None

    def _coerce_parameter_key(self, key: str | int) -> str | int:
        if isinstance(key, int):
            return key
        value = str(key).strip()
        if value.isdigit():
            return int(value)
        return value

    def _normalize_parameter_result(self, result: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(result)
        raw = normalized.get("raw")
        if isinstance(raw, (bytes, bytearray)):
            normalized["raw"] = raw.hex()
        return normalized

    async def async_read_parameter(
        self,
        name_or_idx: str | int,
        *,
        expected_dlc: int | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Read any parameter via RTR using the active client."""
        async with self._lock:
            if not self._connected or self._client is None:
                raise HomeAssistantError("Geen verbinding met de warmtepomp")
            return await self.hass.async_add_executor_job(
                self._sync_read_parameter, name_or_idx, expected_dlc, timeout
            )

    def _sync_read_parameter(
        self,
        name_or_idx: str | int,
        expected_dlc: int | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Synchronous parameter read helper."""
        if self._client is None:
            raise HomeAssistantError("De verbinding met de warmtepomp is niet beschikbaar")
        coerced = self._coerce_parameter_key(name_or_idx)
        if expected_dlc is not None:
            result = self._client.read_parameter_with_validation(
                coerced, expected_dlc=expected_dlc, timeout=timeout
            )
        else:
            result = self._client.read_parameter(coerced, timeout=timeout)
        return self._normalize_parameter_result(result)

    async def async_list_parameters(
        self,
        *,
        name_contains: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return registry parameters for discovery and allowlist usage."""
        return await self.hass.async_add_executor_job(
            self._sync_list_parameters, name_contains, limit
        )

    def _sync_list_parameters(
        self, name_contains: str | None, limit: int | None
    ) -> list[dict[str, Any]]:
        if self._registry is None:
            raise HomeAssistantError("De parameterlijst is niet beschikbaar")

        needle = name_contains.upper() if name_contains else None
        results: list[dict[str, Any]] = []
        for param in self._registry.parameters:
            if needle and needle not in param.text.upper():
                continue
            results.append(
                {
                    "name": param.text,
                    "idx": param.idx,
                    "extid": param.extid,
                    "format": param.format,
                    "min": param.min,
                    "max": param.max,
                    "read": param.read,
                }
            )
            if limit is not None and len(results) >= limit:
                break
        return results

    async def _async_update_data(self) -> BuderusData:
        """Fetch data from the heat pump with a hard per-cycle timeout.

        A wedged cycle (hung serial I/O in the executor, or a stuck lock
        holder) surfaces as TimeoutError instead of blocking the update loop
        forever (issue #10). Repeated timeouts force a full connection
        teardown/rebuild, including a fresh lock object.
        """
        try:
            # asyncio.wait_for, not asyncio.timeout: the library supports
            # Python 3.9+ and asyncio.timeout only exists on 3.11+.
            data = await asyncio.wait_for(
                self._async_update_data_inner(), timeout=UPDATE_CYCLE_TIMEOUT
            )
            self._consecutive_update_timeouts = 0
            return data
        except asyncio.TimeoutError as err:
            self._consecutive_failures += 1
            self._consecutive_update_timeouts += 1
            _LOGGER.error(
                "Uitlezen duurt langer dan %.0f s (poging %d van %d)",
                UPDATE_CYCLE_TIMEOUT,
                self._consecutive_update_timeouts,
                UPDATE_TIMEOUTS_BEFORE_RESET,
            )
            if self._consecutive_update_timeouts >= UPDATE_TIMEOUTS_BEFORE_RESET:
                await self._async_force_reconnect()
            if self._last_known_good_data is not None:
                return self._last_known_good_data
            raise UpdateFailed(
                f"Uitlezen afgebroken na {UPDATE_CYCLE_TIMEOUT:.0f}s"
            ) from err

    async def _async_update_data_inner(self) -> BuderusData:
        """Fetch data from the heat pump with graceful degradation.

        Per FR-011: Always return cached data when available (indefinite retention).
        Only raise UpdateFailed if no cache exists yet.
        """
        async with self._lock:
            if not self._connected:
                # Always return cached data if available (no threshold check)
                if self._last_known_good_data is not None:
                    _LOGGER.warning(
                        "Geen verbinding. Laatste gegevens (%.1f s oud, %d fouten)",
                        (
                            time.time() - self._last_successful_update
                            if self._last_successful_update
                            else 0
                        ),
                        self._consecutive_failures,
                    )
                    return self._last_known_good_data

                # No cache exists yet, trigger reconnection and fail
                await self._handle_connection_failure()
                raise UpdateFailed("Geen verbinding met de warmtepomp (geen opgeslagen gegevens)")

            try:
                # Attempt to fetch fresh data
                fresh_data: BuderusData = await self.hass.async_add_executor_job(
                    self._sync_fetch_data
                )

                # Success! Update cache and reset failure counter
                self._last_known_good_data = fresh_data
                self._last_successful_update = time.time()
                self._consecutive_failures = 0

                return fresh_data

            except Exception as err:
                self._consecutive_failures += 1

                # Classify the error
                error_type = self._classify_error(err)

                if error_type == "persistent":
                    # Persistent connection loss - mark disconnected and reconnect
                    _LOGGER.error(
                        "Aanhoudende verbindingsfout (poging %d): %s",
                        self._consecutive_failures,
                        err,
                    )
                    self._connected = False
                    await self._handle_connection_failure()

                    # Always return stale data if available (no threshold)
                    if self._last_known_good_data is not None:
                        _LOGGER.warning(
                            "Laatste gegevens tijdens verbindingsherstel (%.1f s oud)",
                            (
                                time.time() - self._last_successful_update
                                if self._last_successful_update
                                else 0
                            ),
                        )
                        return self._last_known_good_data
                    raise UpdateFailed(f"Aanhoudende fout: {err}") from err

                elif error_type == "transient":
                    # Transient error - always return stale data if available
                    _LOGGER.warning(
                        "Transient error during update (failure %d): %s",
                        self._consecutive_failures,
                        err,
                    )

                    if self._last_known_good_data is not None:
                        _LOGGER.info(
                            "Returning stale data (age: %.1fs)",
                            (
                                time.time() - self._last_successful_update
                                if self._last_successful_update
                                else 0
                            ),
                        )
                        return self._last_known_good_data

                    # No stale data available - this is a genuine failure
                    raise UpdateFailed(
                        f"Tijdelijke fout zonder opgeslagen gegevens: {err}"
                    ) from err

                else:  # "partial"
                    # Partial failure - already handled in _sync_fetch_data
                    # Always return cached data if available
                    _LOGGER.warning(
                        "Onverwachte gedeeltelijke fout: %s", err
                    )
                    if self._last_known_good_data is not None:
                        return self._last_known_good_data
                    raise UpdateFailed(f"Fout bij het uitlezen: {err}") from err

    def _sync_fetch_data(self) -> BuderusData:
        from .wps11k import sample
        temperatures, state, water = sample(self._client, self._adapter, self.update_interval.total_seconds())
        extra = {}
        for key in self._parameter_allowlist:
            try:
                extra[key] = self._sync_read_parameter(key, timeout=0.6)
            except Exception as exc:
                extra[key] = {"error": str(exc), "decoded": None}
        return BuderusData(
            temperatures=temperatures, compressor_state=state,
            compressor_running=None if state is None else state > 0,
            dhw_active=None if water not in (0,1) else bool(water),
            compressor_blocked=None, energy_blocked=None, g1_active=None,
            dhw_extra_duration=None, heating_season_mode=None, dhw_program_mode=None,
            heating_curve_offset=None, dhw_stop_temp=None, dhw_setpoint=temperatures.get("dhw_target"),
            dhw_gt8_stop_temp=temperatures.get("gt8_stop"), parameter_results=extra,
        )

    def get_data_age_seconds(self) -> int | None:
        """Get age of current data in seconds.

        Returns:
            Age in seconds since last successful update, or None if no data yet.
        """
        if self._last_successful_update is None:
            return None
        return int(time.time() - self._last_successful_update)

    def is_data_stale(self) -> bool:
        """Check if current data is stale (connection issues).

        Returns:
            True if there have been any consecutive failures, False otherwise.
        """
        return self._consecutive_failures > 0
