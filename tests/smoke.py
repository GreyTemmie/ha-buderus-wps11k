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
assert len(entities) == 29 and len(set((e._attr_unique_id for e in entities))) == 29
print('Verified all 29 default entity identifiers')
temp, boost = entities[-2:]
c.async_update_listeners = lambda: None
assert temp._attr_name == 'Room temperature setpoint C1'

class Pump(Port):
    base = 198
    offset = 0
    bad = False
    ignore = False
    hours = 0
    stop = 600

    def write(self, cmd):
        if cmd.startswith(b'T01FD3FE0800000040'):
            self.address = int(cmd[-9:-1], 16)
            assert self.address in (6768, 8360)
            self.sent.append(cmd)
            self.buf = b'Z\r'
        elif cmd == b'R01FDBFE00\r':
            self.sent.append(cmd)
            block = pathlib.Path('custom_components/buderus_wps/wps11k.bin').read_bytes()[self.address:self.address+64]
            if self.bad:
                block = bytes(64)
            self.buf = b''.join((b'T09FDBFE08' + block[i:i + 8].hex().upper().encode() + b'\r' for i in range(0, 64, 8)))
        elif cmd in (b'R0454FFE00\r', b'R04547FE00\r', b'R046C7FE00\r'):
            self.sent.append(cmd)
            idx = (int(cmd[1:9], 16) & 0x03ffffff) >> 14
            data = {339: f'1{self.hours:02X}', 337: f'2{self.stop:04X}', 433: '100'}[idx]
            self.buf = f'T{int(cmd[1:9],16)|0x08000000:08X}{data}\r'.encode()
        elif cmd.startswith(b'T0454FFE0'):
            self.sent.append(cmd)
            assert cmd in (b'T0454FFE0102\r', b'T0454FFE0100\r')
            self.hours = int(cmd[10:12], 16)
        elif cmd.startswith(b'T'):
            self.sent.append(cmd)
            assert cmd.startswith(b'T0447BFE02'), cmd
            wanted = int(cmd[10:14], 16)
            assert abs(self.base - wanted) == 3
            if not self.ignore:
                self.base = wanted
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
    setting(20.0, 'increments')
    setting(19.8)
    assert not writes()
    setting(20.1)
    assert p.base == 201 and len(writes()) == 1
    adapter._next_change = 0
    p.base = 198
    setting(20.4, 'has changed')
    p.base = 201
    p.ignore = True
    setting(20.7, 'did not confirm')
    assert len(writes()) == 2 and temp.goal is None
    p.ignore = False


async def scenarios():
    adapter._next_change = 0
    c.data.temperatures.update(room_base=20.0, room_target=20.0)
    p.base = 200
    await temp.async_set_native_value(21.2)
    assert p.base == 203 and temp.goal == 212
    assert 29 < temp.timer.when() - asyncio.get_running_loop().time() <= 30.1
    assert not c._lock.locked()
    await temp.async_set_native_value(21.5)
    assert p.base == 203 and temp.goal == 215
    async def tick():
        temp.timer.cancel()
        temp.timer = None
        adapter._next_change = 0
        await temp.resume()
    for value in (206, 209, 212, 215):
        await tick()
        assert p.base == value
    assert temp.goal is None and temp.timer is None
    await temp.async_set_native_value(20.0)
    await tick()
    assert p.base == 212
    await temp.async_set_native_value(21.2)
    assert temp.goal is None and temp.timer is None
    await temp.async_set_native_value(20.0)
    p.offset = 3
    await tick()
    assert p.base == 212 and temp.goal is None and 'correction' in temp.error
    p.offset = 0
    await temp.async_set_native_value(20.0)
    c._connected = False
    await tick()
    assert p.base == 209 and temp.goal is None
    c._connected = True
    c.data.temperatures.update(boost_hours=0, boost_stop=60)
    p.stop = 650
    try:
        await boost.async_set_native_value(2)
    except Exception as exc:
        assert 'stop temperature' in str(exc)
    else:
        raise AssertionError
    assert p.hours == 0
    p.stop = 600
    await boost.async_set_native_value(2)
    assert p.hours == 2
    await boost.async_set_native_value(0)
    assert p.hours == 0


with patch('time.sleep', lambda s: None):
    asyncio.run(scenarios())
print('Control tests passed')
