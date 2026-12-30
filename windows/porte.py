"""I collegamenti all'adattatore: porta COM (USB e Bluetooth classico), Bluetooth LE e Wi-Fi. Ognuno ha open, close, read(attesa), write.

L'adattatore scelto e' un testo: "com:COM5", "ble:<indirizzo>", "wifi:<indirizzo>:<porta>", "sim" o "" (nessuno).
"""
import asyncio
import ipaddress
import queue
import re
import socket
import threading
import time
import winreg

import serial
from serial.tools import list_ports

from elm import COMMON
from finta import Simulator

# Prima le velocita' piu' diffuse. Col Bluetooth non conta: va bene la prima.
BAUDS = (38400, 115200, 9600, 230400, 500000)
# Dei cavi USB piu' veloci (vLinker FS, OBDLink EX regolati da altri programmi) o piu' vecchi: solo se le prime tacciono.
USB_BAUDS = (921600, 2000000, 460800, 57600, 19200)
# Servizio, caratteristica che notifica, caratteristica da scrivere: gli stessi di ObdBle.kt.
PROFILES = (
    ("fff0", "fff1", "fff2"), ("ffe0", "ffe1", "ffe1"), ("ffe0", "ffe1", "ffe2"), ("18f0", "2af0", "2af1"),
    ("49535343-fe7d-4ae5-8fa9-9fafd205e455", "49535343-1e4d-4bd9-ba61-23c647249616", "49535343-8841-43f4-a8d4-ecbe34729bb3"),
    ("e7810a71-73ae-499d-8c15-faa9aef0c3f2", "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f", "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"),
    ("6e400001-b5a3-f393-e0a9-e50e24dcca9e", "6e400003-b5a3-f393-e0a9-e50e24dcca9e", "6e400002-b5a3-f393-e0a9-e50e24dcca9e"),
    ("fee0", "fee1", "fee3"), ("1000", "1002", "1001"), ("e010", "e011", "e011"),
    ("0783b03e-8535-b5a0-7140-a304d2495cb7", "0783b03e-8535-b5a0-7140-a304d2495cb8", "0783b03e-8535-b5a0-7140-a304d2495cba"),
    ("e47c8027-cca1-4e3b-981f-bdc47abeb5b5", "cacc07ff-ffff-4c48-8fae-a9ef71b75e26", "1cce1ea8-bd34-4813-a00a-c76e028fadcb"),
)
ADAPTER_SERVICES = ("fff0", "18f0", "beef", "e7810a71-73ae-499d-8c15-faa9aef0c3f2",
                    "0783b03e-8535-b5a0-7140-a304d2495cb7", "e47c8027-cca1-4e3b-981f-bdc47abeb5b5")
# Aggiornamento del modulo Bluetooth (Nordic, Dialog, Silicon Labs, Telink): li' non si scrive mai.
UPDATE = ("fe59", "fef5", "1d14d6ee-fd63-4fa1-bfa4-8f47b42119f0", "00010203-0405-0607-0809-0a0b0c0d1912")


class Busy(OSError):
    """La porta COM e' aperta in un altro programma."""


class BluetoothOff(OSError):
    pass


class WifiOff(OSError):
    """Il PC non e' sulla rete dell'adattatore."""


def skipped(service):
    """Servizi che nella ricerca generica non contano: quelli standard (18xx, tranne 18F0 che e' di Vgate) e gli aggiornamenti."""
    return service in UPDATE or len(service) == 4 and service.startswith("18") and service != "18f0"


def looks_like_obd(name):
    return any(w in name.upper() for w in COMMON["names"])


def short(uuid):
    """"fff1" per gli UUID a 16 bit, l'UUID intero per gli altri."""
    u = str(uuid).lower()
    return u[4:8] if u.startswith("0000") and u.endswith("-0000-1000-8000-00805f9b34fb") else u


def wifi(text):
    """("192.168.0.10", 35000), o None se non e' un indirizzo IPv4 con una porta valida."""
    m = re.fullmatch(r"\s*(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})\s*", text)
    n = [int(p) for p in m[1].split(".")] if m else []
    if not m or max(n) > 255 or not 0 < n[0] < 224 or not 0 < int(m[2]) < 65536:
        return None
    return ".".join(map(str, n)), int(m[2])


def transport(key):
    kind, _, rest = key.partition(":")
    if kind == "sim":
        return Simulator()
    if kind == "com" and re.fullmatch(r"COM\d+", rest):
        return Com(rest)
    if kind == "ble" and rest:
        return Ble(rest)
    if kind == "wifi" and wifi(rest):
        return Tcp(*wifi(rest))
    return None


def bluetooth_name(address):
    """Il nome del dispositivo accoppiato: sta solo nel registro di Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices\{address.lower()}") as k:
            return winreg.QueryValueEx(k, "Name")[0].rstrip(b"\0").decode("utf-8", "replace")
    except OSError:
        return ""


def com_ports():
    """[{key, name}], i probabili adattatori in cima. Ogni Bluetooth accoppiato ha due porte: quella in arrivo non serve."""
    out = []
    for p in list_ports.comports():
        hw = p.hwid or ""
        name = re.sub(r"\s*\(COM\d+\)$", "", p.description or "")
        if "BTHENUM" in hw:
            m = re.search(r"&([0-9A-F]{12})_", hw, re.I)
            if not m or not int(m[1], 16):
                continue
            name = bluetooth_name(m[1]) or name
        out.append({"key": "com:" + p.device, "name": name, "port": p.device, "obd": looks_like_obd(name)})
    return sorted(out, key=lambda d: (not d["obd"], int(re.sub(r"\D", "", d["port"]) or 0)))


class Com:
    def __init__(self, port):
        self.port, self.serial = port, None

    def open(self):
        try:
            self.serial = serial.Serial(self.port, BAUDS[0], timeout=0, write_timeout=3)
        except serial.SerialException as e:
            raise (Busy if "PermissionError" in str(e) else OSError)(f"{self.port}: {e}") from None
        # A una velocita' sbagliata la risposta e' illeggibile o non arriva: si prova con ATE0. Mai una riga vuota: fa ripetere
        # all'adattatore l'ultimo comando, e potrebbe essere la cancellazione dei codici.
        usb = any(p.device == self.port and "USB" in (p.hwid or "") for p in list_ports.comports())
        for baud in BAUDS + (USB_BAUDS if usb else ()):
            try:
                self.serial.baudrate = baud
            except (serial.SerialException, ValueError):
                continue  # le piu' alte non le regge ogni chip
            for _ in range(2):
                self.serial.reset_input_buffer()
                self.write(b"ATE0\r")
                got, end = b"", time.monotonic() + 0.7
                while time.monotonic() < end and b">" not in got:
                    got += self.read(0.1)
                if b">" in got and all(b in b"\r\n\0" or 32 <= b < 127 for b in got):
                    return
        # Muto a tutte: si prosegue con la prima, e' il protocollo a dire che non risponde.
        self.serial.baudrate = BAUDS[0]

    def read(self, wait):
        s = self.serial
        if s is None:
            raise OSError("non collegato")
        try:
            s.timeout = wait
            return s.read(max(1, s.in_waiting))
        except (serial.SerialException, TypeError, AttributeError) as e:  # chiusa da un altro thread
            raise OSError(str(e)) from None

    def write(self, data):
        s = self.serial
        if s is None:
            raise OSError("non collegato")
        try:
            s.write(data)
        except serial.SerialException as e:
            raise OSError(str(e)) from None

    def close(self):
        s, self.serial = self.serial, None
        if s:
            s.close()


class Tcp:
    def __init__(self, host, port):
        self.address, self.socket = (host, port), None

    def open(self):
        try:
            self.socket = socket.create_connection(self.address, 6)
        except OSError:
            if not self.on_link():
                raise WifiOff("il PC non e' sul Wi-Fi dell'adattatore") from None
            raise
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def on_link(self):
        """Il PC esce verso l'adattatore da una rete sua vicina (gli adattatori fanno reti da 254 indirizzi)?"""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(self.address)  # non manda niente: dice solo da che parte si passerebbe
                own = s.getsockname()[0]
        except OSError:
            return False
        return ipaddress.ip_address(self.address[0]) in ipaddress.ip_network(own + "/24", strict=False)

    def read(self, wait):
        s = self.socket
        if s is None:
            raise OSError("non collegato")
        s.settimeout(max(wait, 0.001))
        try:
            data = s.recv(1024)
        except TimeoutError:
            return b""
        if not data:
            raise OSError("l'adattatore ha chiuso il collegamento")
        return data

    def write(self, data):
        if self.socket is None:
            raise OSError("non collegato")
        self.socket.settimeout(3)
        self.socket.sendall(data)

    def close(self):
        s, self.socket = self.socket, None
        if s:
            s.close()


class Loop:
    """Il Bluetooth LE vuole asyncio: un ciclo solo, su un suo thread, avviato quando serve."""
    loop = None
    guard = threading.Lock()

    @classmethod
    def run(cls, job, timeout):
        with cls.guard:
            if cls.loop is None:
                cls.loop = asyncio.new_event_loop()
                threading.Thread(target=cls.loop.run_forever, daemon=True).start()
        f = asyncio.run_coroutine_threadsafe(job, cls.loop)
        try:
            return f.result(timeout)
        except TimeoutError:
            f.cancel()
            raise OSError("il Bluetooth LE non risponde") from None
        except OSError:
            raise
        except Exception as e:
            raise OSError(f"{type(e).__name__}: {e}") from None


async def radio_on():
    from winrt.windows.devices.radios import Radio, RadioKind, RadioState
    radios = [r for r in await Radio.get_radios_async() if r.kind == RadioKind.BLUETOOTH]
    return any(r.state == RadioState.ON for r in radios)


def ble_scan(seconds=8):
    """Adattatori Bluetooth LE vicini. Quelli senza nome si mostrano solo se dichiarano un servizio da adattatore."""
    from bleak import BleakScanner

    async def job():
        if not await radio_on():
            raise BluetoothOff("Bluetooth spento")
        found = await BleakScanner.discover(seconds, return_adv=True)
        out = []
        for device, adv in found.values():
            name = adv.local_name or device.name or ("OBD ?" if any(short(u) in ADAPTER_SERVICES for u in adv.service_uuids) else "")
            if name:
                out.append({"key": "ble:" + device.address, "name": name, "obd": looks_like_obd(name), "rssi": adv.rssi})
        return sorted(out, key=lambda d: (not d["obd"], -d["rssi"]))
    return Loop.run(job(), seconds + 10)


def pick(services):
    """(notifica, scrittura): prima le coppie conosciute, poi un servizio qualsiasi che le abbia."""
    notifies = lambda c: {"notify", "indicate"} & set(c.properties)
    writes = lambda c: {"write", "write-without-response"} & set(c.properties)
    by = {short(s.uuid): s.characteristics for s in services}
    for service, notify, write in PROFILES:
        n = next((c for c in by.get(service, ()) if short(c.uuid) == notify and notifies(c)), None)
        w = next((c for c in by.get(service, ()) if short(c.uuid) == write and writes(c)), None)
        if n and w:
            return n, w
    for service, chars in by.items():
        n = next((c for c in chars if notifies(c)), None)
        w = next((c for c in chars if writes(c) and c is not n), None) or next((c for c in chars if writes(c)), None)
        if not skipped(service) and n and w:
            return n, w
    return None


class Ble:
    def __init__(self, address):
        self.address, self.client, self.channel = address, None, None
        self.inbox, self.lost = queue.Queue(), False

    def open(self):
        from bleak import BleakClient, BleakScanner

        async def job():
            if not await radio_on():
                raise BluetoothOff("Bluetooth spento")
            device = await BleakScanner.find_device_by_address(self.address, 10)
            if device is None:
                raise OSError("l'adattatore Bluetooth LE non risponde (spento o lontano?)")
            c = BleakClient(device, disconnected_callback=lambda _: setattr(self, "lost", True), timeout=15)
            await c.connect()
            self.client = c
            pair = pick(c.services)
            if not pair:
                raise OSError("l'adattatore Bluetooth LE non ha un canale seriale conosciuto: " +
                              " ".join(f"{short(s.uuid)}[{','.join(short(x.uuid) for x in s.characteristics)}]" for s in c.services))
            listen = lambda: c.start_notify(pair[0], lambda _, data: self.inbox.put(bytes(data)))
            try:
                await listen()
            except Exception as first:  # OBDLink CX e WiCAN rispondono solo da accoppiati
                try:
                    await c.pair()
                    await listen()
                except Exception as e:
                    raise OSError(f"l'adattatore Bluetooth LE va accoppiato nelle impostazioni di Windows ({first}; {e})") from None
            self.channel = pair[1]
        Loop.run(job(), 75)

    def read(self, wait):
        try:
            return self.inbox.get(timeout=wait) if wait else self.inbox.get_nowait()
        except queue.Empty:
            if self.lost or self.client is None:
                raise OSError("collegamento Bluetooth LE perso") from None
            return b""

    def write(self, data):
        if self.client is None or self.lost:
            raise OSError("collegamento Bluetooth LE perso")
        answer = "write-without-response" not in self.channel.properties

        async def job():
            for i in range(0, len(data), 20):  # il massimo che va bene a tutti
                await self.client.write_gatt_char(self.channel, data[i:i + 20], response=answer)
        Loop.run(job(), 5)

    def close(self):
        c, self.client = self.client, None
        if c:
            try:
                Loop.run(c.disconnect(), 5)
            except OSError:
                pass
