#!/usr/bin/env /usr/bin/python3
"""Pair one BlueZ device with a user-supplied PIN/passkey.

This helper deliberately exists outside CURNT's venv: Debian's python3-dbus and
python3-gi packages bind to the system Python.  The agent lives only for this
single pairing attempt and only answers authentication requests for the exact
selected device.
"""
from __future__ import annotations

import re
import sys

import dbus
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib

BLUEZ = "org.bluez"
AGENT_IFACE = "org.bluez.Agent1"
AGENT_PATH = "/org/curnt/BluetoothPairingAgent"
ADDRESS_RE = re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")

class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"

class Agent(dbus.service.Object):
    def __init__(self, bus, target_path: str, pin: str):
        super().__init__(bus, AGENT_PATH)
        self.target_path = target_path
        self.pin = pin

    def _target(self, device):
        if str(device) != self.target_path:
            raise Rejected("CURNT pairing agent only authorizes the selected device")

    @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
    def Release(self):
        return

    @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="s")
    def RequestPinCode(self, device):
        self._target(device)
        return self.pin

    @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="u")
    def RequestPasskey(self, device):
        self._target(device)
        if not self.pin.isdigit():
            raise Rejected("The selected device requested a numeric passkey")
        value = int(self.pin)
        if not 0 <= value <= 999999:
            raise Rejected("Passkey outside BlueZ range")
        return dbus.UInt32(value)

    @dbus.service.method(AGENT_IFACE, in_signature="ou", out_signature="")
    def RequestConfirmation(self, device, passkey):
        self._target(device)
        # The pairing was explicitly initiated for this exact address from the
        # authenticated CURNT UI.  Confirmation is scoped to this one attempt.
        return

    @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        self._target(device)
        return

    @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
    def AuthorizeService(self, device, uuid):
        self._target(device)
        return

    @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
    def DisplayPinCode(self, device, pincode):
        self._target(device)
        return

    @dbus.service.method(AGENT_IFACE, in_signature="ouq", out_signature="")
    def DisplayPasskey(self, device, passkey, entered):
        self._target(device)
        return

    @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
    def Cancel(self):
        return


def find_device(bus, address: str) -> str:
    manager = dbus.Interface(bus.get_object(BLUEZ, "/"), "org.freedesktop.DBus.ObjectManager")
    wanted = address.upper()
    for path, interfaces in manager.GetManagedObjects().items():
        props = interfaces.get("org.bluez.Device1")
        if props and str(props.get("Address", "")).upper() == wanted:
            return str(path)
    raise RuntimeError("Bluetooth-Gerät ist nicht mehr im BlueZ-Cache. Bitte erneut suchen.")


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: bluetooth_pair_pin.py ADDRESS PIN", file=sys.stderr)
        return 2
    address, pin = sys.argv[1].strip().upper(), sys.argv[2].strip()
    if not ADDRESS_RE.fullmatch(address):
        print("Ungültige Bluetooth-Adresse.", file=sys.stderr)
        return 2
    if not (1 <= len(pin) <= 16) or any(ord(c) < 32 or ord(c) > 126 for c in pin):
        print("Bluetooth-PIN muss 1 bis 16 druckbare Zeichen enthalten.", file=sys.stderr)
        return 2

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    target_path = find_device(bus, address)
    agent = Agent(bus, target_path, pin)
    manager = dbus.Interface(bus.get_object(BLUEZ, "/org/bluez"), "org.bluez.AgentManager1")
    device = dbus.Interface(bus.get_object(BLUEZ, target_path), "org.bluez.Device1")
    loop = GLib.MainLoop()
    outcome = {"error": None, "done": False}

    def ok():
        outcome["done"] = True
        loop.quit()

    def failed(error):
        outcome["error"] = str(error)
        loop.quit()

    def timeout():
        if not outcome["done"] and outcome["error"] is None:
            outcome["error"] = "Bluetooth-Pairing hat das Zeitlimit überschritten."
            try:
                device.CancelPairing()
            except Exception:
                pass
            loop.quit()
        return False

    registered = False
    try:
        manager.RegisterAgent(AGENT_PATH, "KeyboardDisplay")
        registered = True
        # Do not become the global default agent. Device1.Pair will use an
        # application agent registered by this process for the pairing request.
        device.Pair(reply_handler=ok, error_handler=failed, timeout=35000)
        GLib.timeout_add_seconds(35, timeout)
        loop.run()
    finally:
        if registered:
            try:
                manager.UnregisterAgent(AGENT_PATH)
            except Exception:
                pass
        try:
            agent.remove_from_connection()
        except Exception:
            pass

    if outcome["error"]:
        print(outcome["error"], file=sys.stderr)
        return 1
    print("paired")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
