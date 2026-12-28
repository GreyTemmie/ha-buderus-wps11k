"""Eén afgebakende opdracht voor de basisinstelling van kring 1."""
import math
import time
from pathlib import Path
from .buderus_wps import USBtinAdapter

BASE = "ROOM_SETPOINT_BASE_TEMP"
TARGET = "ROOM_SETPOINT_TEMP"
OFFSET = 6768
SIZE = 64
MIN, MAX = 160, 240


class Instelfout(Exception):
    pass


def tienden(value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not MIN <= value * 10 <= MAX
            or abs(value * 10 - round(value * 10)) > 1e-6):
        raise Instelfout("Kies 16,0 tot en met 24,0 °C met één decimaal.")
    return round(value * 10)


def controleer_profiel(client, adapter):
    p = client.get(BASE)
    q = client.get(TARGET)
    if ((p.idx, p.extid, p.min, p.max, p.format) != (286, "EE6446CFDB00E8", 100, 350, "tem")
            or (q.idx, q.extid) != (382, "0EF53B34510189")):
        raise Instelfout("Het pompmodel of de parameterlijst komt niet overeen.")
    adapter.verify()
    # Alleen de vaste tabeluitsnede rond het volledige record van index 286.
    expected = Path(__file__).with_name("wps11k.bin").read_bytes()[OFFSET:OFFSET+SIZE]
    adapter.flush_input_buffer()
    USBtinAdapter._write_command(adapter, b"T01FD3FE080000004000001A70\r")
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
        raise Instelfout("De pomp bevestigde het parameterblok voor de kamertemperatuur niet. Er is niets ingesteld.")


def lees_paar(client):
    def lees(key):
        raw = client.read_value(key, timeout=.8)
        if len(raw) != 2 or not 100 <= int.from_bytes(raw, "big") <= 350:
            raise Instelfout("De kamertemperatuurinstelling kon niet betrouwbaar worden gelezen.")
        return int.from_bytes(raw, "big")
    return lees(BASE), lees(TARGET)


def instellen(client, adapter, value, previous):
    wanted, before = tienden(value), tienden(previous)
    if client._adapter is not adapter or not adapter.is_open:
        raise Instelfout("Controleer de USB-verbinding.")
    if time.monotonic() < getattr(adapter, "_volgende_wijziging", 0):
        raise Instelfout("Wacht minstens 30 seconden tussen twee wijzigingen.")
    try:
        controleer_profiel(client, adapter)
        base, target = lees_paar(client)
    except Instelfout:
        raise
    except Exception as exc:
        raise Instelfout("De controle van de pomp is mislukt. Er is niets ingesteld.") from exc
    if base != target:
        raise Instelfout("De regeling corrigeert de basiswaarde. Controleer de HRC2 op stand 0 en het tijdprogramma.")
    if base != before:
        raise Instelfout("De basiswaarde is inmiddels veranderd. Controleer de actuele instelling.")
    if wanted == base:
        return
    if abs(wanted-base) > 20:
        raise Instelfout("Wijzig de basiswaarde met maximaal 2,0 °C per keer.")
    # Vaste aanvraag-ID 0x04003FE0 | (286 << 14), twee bytes in tienden.
    # Geen vrij instelbaar adres, geen tweede schrijfpoging bij een time-out.
    adapter._volgende_wijziging = time.monotonic() + 30
    try:
        USBtinAdapter._write_command(adapter, f"T0447BFE02{wanted:04X}\r".encode("ascii"))
        for delay in (.5, 1, 2):
            time.sleep(delay)
            try:
                pair = lees_paar(client)
            except Exception:
                continue
            if pair == (wanted, wanted):
                return
    except Exception as exc:
        raise Instelfout("Verzending onzeker. Controleer de waarde op de pomp voordat je verdergaat.") from exc
    raise Instelfout("De pomp heeft de nieuwe basis- en doelwaarde niet beide bevestigd. Controleer de pomp. Er volgt geen tweede schrijfopdracht.")
