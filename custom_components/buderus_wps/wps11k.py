"""WPS11K read profile. See control.py for setpoint changes."""
import hashlib
import logging
import time
import re
from dataclasses import replace
from pathlib import Path
from .buderus_wps import USBtinAdapter, CANMessage, HeatPump, HeatPumpClient
from .buderus_wps.element_discovery import ElementListParser

LOG = logging.getLogger(__name__)
SIGNATURE = bytes.fromhex("0000D548053D01")
HASH = "d2bda46343046bd31608cee1b0cc89bd70e71fa04acc748a2fde079f74325234"
ROOM = {0x0C14C060: "room_c1", 0x0C084060: "setpoint_c1", 0x0C048060: "hrc2_demand"}
TEMPS = {
    "outdoor": "GT2_TEMP", "supply": "GT8_TEMP", "return_temp": "GT9_TEMP",
    "dhw": "GT3_TEMP", "brine_in": "GT10_TEMP", "brine_out": "GT11_TEMP",
    "gt1": "GT1_TEMP", "gt5": "GT5_TEMP", "room_target": "ROOM_SETPOINT_TEMP",
    "room_base": "ROOM_SETPOINT_BASE_TEMP", "curve": "HEATING_CURVE_VALUE",
    "gt3_start": "DHW_GT3_START_TEMP", "gt8_stop": "DHW_GT8_STOP_TEMP",
    "start_comfort": "DHW_GT3_START_TEMP_COMFORT", "start_eco": "DHW_GT3_START_TEMP_ECONOMY",
    "stop_comfort": "DHW_GT8_STOP_TEMP_COMFORT", "stop_eco": "DHW_GT8_STOP_TEMP_ECONOMY",
    "dhw_target": "DHW_CALCULATED_SETPOINT_TEMP",
}
LABELS = {
    "gt1":"GT1 Heating circuit supply temperature", "gt5":"GT5 Room temperature",
    "room_target":"Effective room setpoint C1", "room_base":"Base room setpoint",
    "curve":"Heating curve value", "gt3_start":"Hot water start threshold (GT3)",
    "start_comfort":"Comfort hot water start temperature", "start_eco":"Eco hot water start temperature",
    "stop_comfort":"Comfort hot water stop temperature", "stop_eco":"Eco hot water stop temperature",
    "dhw_target":"Calculated hot water setpoint",
    "hrc2_demand":"HRC2 signal C1 (0C048060)", "setpoint_c1":"HRC2 signal C1 (0C084060)",
}

def registry():
    raw = Path(__file__).with_name("wps11k.bin").read_bytes()
    if hashlib.sha256(raw).hexdigest() != HASH:
        raise ValueError("WPS11K profile mismatch")
    elements = ElementListParser().parse_data_chunk(raw)
    hp = HeatPump()
    keep = {el.text.upper() for el in elements}
    hp._params_by_name = {k:v for k,v in hp._params_by_name.items() if k in keep}
    hp.update_from_discovery(elements)
    # Remove every unmatched static name, including DHW_USER_SET_START_TEMP.
    names = {}
    for el in elements:
        p = hp.get_parameter(el.text)
        if p is None or (p.idx, p.extid) != (el.idx, el.extid):
            raise ValueError("Invalid WPS mapping: " + el.text)
        names[el.text.upper()] = replace(p, read=1)
    hp._params_by_name = names
    hp._params_by_idx = {p.idx:p for p in names.values()}
    if len(names) != 1341 or len(hp._params_by_idx) != 1341:
        raise ValueError("Duplicate or incomplete WPS profile")
    return hp

class MonitorAdapter(USBtinAdapter):
    def __init__(self, port, hp):
        super().__init__(port, timeout=1.0)
        self.pending = bytearray()
        self.room = {}
        self.allowed = {b"C\r", b"V\r", b"v\r", b"S4\r", b"O\r", b"R01FD7FE00\r"}
        self.allowed.update(f"R{0x04003FE0 | (p.idx << 14):08X}0\r".encode()
                            for p in hp.parameters)

    def _write_command(self, command):
        if command not in self.allowed:
            raise PermissionError("WPS11K monitor: only profile RTR requests allowed")
        super()._write_command(command)

    def flush_input_buffer(self):
        self.pending.clear()
        super().flush_input_buffer()

    def _read_frame(self, timeout=5.0):
        # Keep all remaining frames as well as a partial trailing line.
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if b"\r" not in self.pending:
                if not self.is_open:
                    raise ConnectionError("USBtin disconnected")
                self.pending.extend(self._serial.read(min(8192,self._serial.in_waiting or 1)))
                if len(self.pending)>65536:
                    raise ValueError("USBtin stream without delimiters")
                continue
            line, _, self.pending = self.pending.partition(b"\r")
            if not re.fullmatch(rb"T[0-9A-Fa-f]{8}[0-8][0-9A-Fa-f]*", line):
                continue
            size = int(line[9:10])
            if len(line) not in (10+2*size,14+2*size):
                continue
            frame = CANMessage.from_usbtin_format(line[:10+2*size].decode("ascii"))
            key = ROOM.get(frame.arbitration_id)
            if key and size == 2:
                val = int.from_bytes(frame.data, "big", signed=True)/10
                if -10 <= val <= 50:
                    self.room[key] = (time.monotonic(), val)
            return frame
        return None

    def verify(self):
        self.flush_input_buffer()
        self._write_command(b"R01FD7FE00\r")
        end = time.monotonic()+5
        while time.monotonic()<end:
            frame = self._read_frame(0.25)
            if frame and frame.arbitration_id == 0x09FD7FE0:
                if frame.data != SIGNATURE:
                    raise ValueError("Parameter table mismatch. Polling stopped.")
                return
        raise TimeoutError("WPS11K table signature not received")

class MonitorClient(HeatPumpClient):
    def write_value(self, *args, **kwargs):
        raise PermissionError("Generic parameter writes are disabled")

def connect(port):
    hp = registry()
    adapter = MonitorAdapter(port, hp)
    try:
        adapter.connect()
        adapter._serial.timeout = 0.05
        adapter.verify()
        return hp, adapter, MonitorClient(adapter,hp)
    except BaseException:
        adapter.disconnect()
        raise

def sample(client,adapter,interval):
    # Collect C1 reports separately from indexed reads. Expire old samples.
    end = time.monotonic()+5
    while time.monotonic()<end:
        adapter._read_frame(0.1)
    def read(name):
        try:
            return client.read_value(name,timeout=0.65)
        except Exception as exc:
            LOG.debug("No value for %s: %s",name,exc)
            return b""
    values={}
    for key,name in TEMPS.items():
        raw=read(name)
        if len(raw)!=2 or raw == b"\xde\xad":
            continue
        val=int.from_bytes(raw,"big",signed=True)/10
        if key in ("outdoor","brine_in","brine_out"):
            bounds=(-55,80)
        elif key in ("gt5","room_target","room_base"):
            bounds=(-10,50)
        elif key in ("gt3_start","gt8_stop","start_comfort","stop_comfort","start_eco","stop_eco","dhw_target"):
            bounds=(1,99)
        else:
            bounds=(-10,110)
        if bounds[0]<=val<=bounds[1]:
            values[key]=val
    if not values:
        raise ConnectionError("No valid temperature readings from WPS11K")
    for key,(when,value) in adapter.room.copy().items():
        if time.monotonic()-when <= max(90,interval*3):
            values[key]=value
    def state(name):
        raw=read(name)
        if len(raw)==1 and raw[0] != 255:
            return raw[0]
        return None
    for key, name, sizes, low, high in (
        ("boost_hours", "XDHW_TIME", (1, 2), 0, 48),
        ("boost_request", "XDHW_REQUEST", (1,), 0, 1),
        ("boost_stop", "XDHW_STOP_TEMP", (2,), 500, 650),
    ):
        raw = read(name)
        value = int.from_bytes(raw, "big")
        if len(raw) in sizes and low <= value <= high:
            values[key] = value / 10 if key == "boost_stop" else value
    return values, state("COMPRESSOR_STATE"), state("PUMP_DHW_ACTIVE")
