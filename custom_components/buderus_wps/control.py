"""Bounded room and extra hot water controls for WPS11K."""
import math
import time
from pathlib import Path
from .buderus_wps import USBtinAdapter

BASE = "ROOM_SETPOINT_BASE_TEMP"
TARGET = "ROOM_SETPOINT_TEMP"
OFFSET = 6768
SIZE = 64
MIN, MAX = 160, 240


class SetpointError(Exception):
    pass


def to_tenths(value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not MIN <= value * 10 <= MAX
            or abs(value * 10 - round(value * 10)) > 1e-6):
        raise SetpointError("Choose a temperature from 16.0 to 24.0 °C with one decimal place.")
    return round(value * 10)


def verify_profile(client, adapter):
    p = client.get(BASE)
    q = client.get(TARGET)
    if ((p.idx, p.extid, p.min, p.max, p.format) != (286, "EE6446CFDB00E8", 100, 350, "tem")
            or (q.idx, q.extid) != (382, "0EF53B34510189")):
        raise SetpointError("Heat pump model or parameter table mismatch.")
    verify_block(adapter, OFFSET)


def verify_block(adapter, offset):
    adapter.verify()

    expected = Path(__file__).with_name("wps11k.bin").read_bytes()[offset:offset+SIZE]
    adapter.flush_input_buffer()
    USBtinAdapter._write_command(adapter, f"T01FD3FE0800000040{offset:08X}\r".encode())
    time.sleep(.15)
    USBtinAdapter._write_command(adapter, b"R01FDBFE00\r")
    end = time.monotonic() + 2.5
    block = bytearray()
    while len(block) < SIZE and time.monotonic() < end:
        frame = adapter._read_frame(.15)
        if frame and frame.arbitration_id == 0x09FDBFE0:
            if len(frame.data) != 8:
                break
            block.extend(frame.data)
    if len(block) != SIZE or block != expected:
        raise SetpointError("The parameter block could not be verified. No change was sent.")


def read_pair(client):
    def read_value_checked(key):
        raw = client.read_value(key, timeout=.8)
        if len(raw) != 2 or not 100 <= int.from_bytes(raw, "big") <= 350:
            raise SetpointError("Could not read the room setpoint reliably.")
        return int.from_bytes(raw, "big")
    return read_value_checked(BASE), read_value_checked(TARGET)


def set_room_temperature(client, adapter, value, previous):
    wanted, before = to_tenths(value), to_tenths(previous)
    if client._adapter is not adapter or not adapter.is_open:
        raise SetpointError("Check the USB connection.")
    if time.monotonic() < getattr(adapter, "_next_change", 0):
        raise SetpointError("Wait at least 30 seconds between changes.")
    try:
        verify_profile(client, adapter)
        base, target = read_pair(client)
    except SetpointError:
        raise
    except Exception as exc:
        raise SetpointError("Heat pump verification failed. No change was sent.") from exc
    if base != target:
        raise SetpointError("A correction is active. Check the schedule and set the HRC2 dial to zero.")
    if base != before:
        raise SetpointError("The base setpoint has changed. Check its current value.")
    if wanted == base:
        return
    if abs(wanted-base) != 3:
        raise SetpointError("Each room change must be exactly 0.3 °C.")
    # Fixed request ID 0x04003FE0 | (286 << 14), two bytes in tenths.
    # Fixed address. Never repeat a write on timeout.
    adapter._next_change = time.monotonic() + 30
    try:
        USBtinAdapter._write_command(adapter, f"T0447BFE02{wanted:04X}\r".encode("ascii"))
        for delay in (.5, 1, 2):
            time.sleep(delay)
            try:
                pair = read_pair(client)
            except Exception:
                continue
            if pair == (wanted, wanted):
                return
    except Exception as exc:
        raise SetpointError("Delivery uncertain. Check the heat pump before continuing.") from exc
    raise SetpointError("The pump did not confirm both setpoints. Check the controller. No write retry will be sent.")


def set_boost(client, adapter, hours, previous, stop):
    """Use only the controller's extra water duration. Never adjust thresholds."""
    if type(hours) is not int or hours not in range(4):
        raise SetpointError("Choose 0, 1, 2 or 3 hours.")
    p = client.get("XDHW_TIME")
    if (client._adapter is not adapter or not adapter.is_open or
            (p.idx, p.extid, p.min, p.max) != (339, "E1263DCA71010F", 0, 48)):
        raise SetpointError("Check the USB connection and WPS11K profile.")
    verify_block(adapter, 8360)
    raw = client.read_value("XDHW_TIME", timeout=.8)
    if len(raw) not in (1, 2) or int.from_bytes(raw, "big") != previous:
        raise SetpointError("Boost duration changed or unavailable. Refresh first.")
    if hours == previous:
        return
    if hours:
        target = client.read_value("XDHW_STOP_TEMP", timeout=.8)
        request = client.read_value("XDHW_REQUEST", timeout=.8)
        if previous or request != b"\x00":
            raise SetpointError("Check the existing boost on the controller.")
        if len(target) != 2 or int.from_bytes(target, "big") / 10 != stop or not 50 <= stop <= 60:
            raise SetpointError("Check the boost stop temperature. Starts require 50–60 °C.")
    # Mirror the verified duration field width. No generic write path.
    payload = hours.to_bytes(len(raw), "big").hex().upper()
    try:
        USBtinAdapter._write_command(adapter, f"T0454FFE0{len(raw)}{payload}\r".encode())
        for delay in (.5, 1, 2):
            time.sleep(delay)
            if client.read_value("XDHW_TIME", timeout=.8) == hours.to_bytes(len(raw), "big"):
                return
    except Exception as exc:
        raise SetpointError("Boost delivery uncertain. Check the controller.") from exc
    raise SetpointError("Boost duration unconfirmed. Check the controller. No retry sent.")
