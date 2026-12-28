"""Offline simulation. Run from repository root with assertions enabled."""
import sys, types, pathlib

def stub(name, **kwargs):
    obj = types.ModuleType(name)
    obj.__dict__.update(kwargs)
    sys.modules[name] = obj
    return obj
stub('serial', Serial=object, SerialException=OSError, SerialTimeoutException=TimeoutError)
stub('comp', __path__=['custom_components/buderus_wps'])
from comp import wps11k as w
hp = w.registry()
assert not hp.get_parameter('DHW_USER_SET_START_TEMP') and hp.get_parameter(498).text == 'ROOM_PROGRAM_1_TUE'
assert hp.get_parameter('COMPRESSOR_BLOCKED').idx == 971
assert not hp.list_writable_parameters()
assert len(hp.parameters) == 1341

class Port:
    is_open = True
    buf = b''

    def __init__(self):
        self.sent = []

    def write(self, cmd):
        self.sent.append(cmd)
        if cmd == b'R01FD7FE00\r':
            self.buf = b'\rT09FD7FE070000D548053D01\r'
        elif cmd.startswith(b'R'):
            a = int(cmd[1:9], 16)
            i = (a & 67108863) >> 14
            data = '101' if i in (209, 660) else '201CC' if i == 313 else '200D1'
            self.buf = b'\rT0C14C060200D1\r' + f'T{a | 134217728:08X}{data}\r'.encode()
        return len(cmd)

    def reset_input_buffer(self):
        self.buf = b''

    def close(self):
        self.is_open = False

    @property
    def in_waiting(self):
        return min(123, len(self.buf))

    def read(self, n):
        out, self.buf = (self.buf[:n], self.buf[n:])
        return out
adapter = w.MonitorAdapter('/dev/ttyACM0', hp)
p = adapter._serial = Port()
adapter.verify()
for command in (b'T04003FE0101\r', b'R01FDBFE00\r', b'R04003FE00\rT01000000100\r'):
    try:
        adapter._write_command(command)
    except PermissionError:
        pass
    else:
        raise AssertionError
client = w.MonitorClient(adapter, hp)
print(client.read_value('GT2_TEMP'))

class Base:

    def __class_getitem__(cls, k):
        return cls

    def __init__(self, *args, **kw):
        self.__dict__.update(kw)
stub('homeassistant', __path__=[])
stub('homeassistant.core', HomeAssistant=Base)
stub('homeassistant.exceptions', HomeAssistantError=Exception)
stub('homeassistant.helpers', __path__=[])
stub('homeassistant.helpers.update_coordinator', DataUpdateCoordinator=Base, UpdateFailed=Exception, CoordinatorEntity=Base)
from comp.coordinator import BuderusCoordinator
c = BuderusCoordinator(None, '/dev/ttyACM0', 60, [])
c._client = client
c._adapter = adapter
c._registry = hp
c.data = c._sync_fetch_data()
print(c.data.temperatures, c.data.compressor_running)
assert c.data.temperatures['gt3_start'] == 46 and c.data.compressor_running
assert all((cmd.startswith(b'R') for cmd in p.sent))
assert all((int(cmd[1:9], 16) != 67125216 | 498 << 14 for cmd in p.sent))
print('Read-only polling passed')
import asyncio

class Parent:

    def __init__(self, coordinator):
        self.coordinator = coordinator

    def __class_getitem__(cls, k):
        return cls

class Entity:
    pass
sys.modules['homeassistant.helpers.update_coordinator'].CoordinatorEntity = Parent
stub('homeassistant.components', __path__=[])
stub('homeassistant.config_entries', ConfigEntry=Base)
stub('homeassistant.const', UnitOfTemperature=Base(CELSIUS='C'))
stub('homeassistant.helpers.entity_platform', AddEntitiesCallback=Base)
stub('homeassistant.helpers.device_registry', DeviceInfo=dict)
stub('homeassistant.components.sensor', SensorDeviceClass=Base(TEMPERATURE='t'), SensorStateClass=Base(MEASUREMENT='m'), SensorEntity=Entity)
stub('homeassistant.components.switch', SwitchEntity=Entity)
stub('homeassistant.components.binary_sensor', BinarySensorDeviceClass=Base(RUNNING='r'), BinarySensorEntity=Entity)
from comp import sensor, binary_sensor, switch
entities = []
for mod in [sensor, binary_sensor, switch]:
    asyncio.run(mod.async_setup_entry(Base(data={'buderus_wps': {'abc': {'coordinator': c}}}), Base(entry_id='abc'), entities.extend))
assert len(set((e._attr_unique_id for e in entities))) == len(entities)
assert next((e for e in entities if e.entity_key == 'temp_gt3_start')).native_value == 46.0
assert all((not hasattr(e, 'async_turn_on') or e.entity_key == 'usb_connection' for e in entities))
assert next((e for e in entities if e.entity_key == 'temp_outdoor'))._attr_name == 'GT2 Outdoor temperature'
stub('homeassistant.components.number', NumberMode=Base(BOX='box'), NumberDeviceClass=Base(TEMPERATURE='t'), NumberEntity=Entity)
from comp import number, control
from unittest.mock import patch
Parent.available = True
c._connected = True
c._manually_disconnected = False
c.hass = Base(async_add_executor_job=lambda f, *args: asyncio.create_task(asyncio.to_thread(f, *args)))

async def refresh():
    pass
c.async_request_refresh = refresh
asyncio.run(number.async_setup_entry(Base(data={'buderus_wps': {'abc': {'coordinator': c}}}), Base(entry_id='abc'), entities.extend))
assert len(entities) == 28 and len(set((e._attr_unique_id for e in entities))) == 28
print('Verified all 28 default entity identifiers')
temp = entities[-1]
assert temp._attr_name == 'Room temperature setpoint C1'

class Pump(Port):
    base = 198
    offset = 0
    bad = False
    ignore = False

    def write(self, cmd):
        if cmd == b'T01FD3FE080000004000001A70\r':
            self.sent.append(cmd)
            self.buf = b'Z\r'
        elif cmd == b'R01FDBFE00\r':
            self.sent.append(cmd)
            block = pathlib.Path('custom_components/buderus_wps/wps11k.bin').read_bytes()[6768:6832]
            if self.bad:
                block = bytes(64)
            self.buf = b''.join((b'T09FDBFE08' + block[i:i + 8].hex().upper().encode() + b'\r' for i in range(0, 64, 8)))
        elif cmd.startswith(b'T'):
            self.sent.append(cmd)
            assert cmd == b'T0447BFE0200C9\r', cmd
            if not self.ignore:
                self.base = 201
        elif cmd in (b'R0447BFE00\r', b'R045FBFE00\r'):
            self.sent.append(cmd)
            val = self.base + (self.offset if cmd == b'R045FBFE00\r' else 0)
            self.buf = f'T{int(cmd[1:9], 16) | 134217728:08X}2{val:04X}\r'.encode()
        else:
            return super().write(cmd)
        return len(cmd)
p = adapter._serial = Pump()

def writes():
    return [a for a in p.sent if a.startswith(b'T0447')]

def setting(x, expected=None):
    try:
        asyncio.run(temp.async_set_native_value(x))
    except Exception as e:
        if not expected or expected not in str(e):
            raise
    else:
        assert not expected
with patch('time.sleep', lambda s: None):
    for i, correction in [(198, 0), (213, 1.5), (228, 3)]:
        c.data.temperatures.update(room_base=19.8, room_target=i / 10)
        assert next((e for e in entities if e.entity_key == 'correctie_c1')).native_value == correction
    for x in (10, 24.1, 19.88, False, float('nan')):
        setting(x, 'Choose')
    p.bad = True
    setting(20.1, 'parameter block')
    p.bad = False
    p.offset = 15
    setting(20.1, 'correction is active')
    p.offset = 0
    setting(22, 'maximum')
    setting(19.8)
    assert not writes()
    setting(20.1)
    assert p.base == 201 and len(writes()) == 1
    setting(20.1, '30 seconds')
    adapter._next_change = 0
    setting(20.1, 'has changed')
    p.base = 198
    p.ignore = True
    setting(20.1, 'did not confirm')
    assert len(writes()) == 2
print('Control tests passed')
