from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from curnt.hardware.platform import supports_local_pi_hardware

LOG = logging.getLogger("curnt.network_watchdog")
POLL_SECONDS = 15
STARTUP_GRACE_SECONDS = 60
MISSING_GRACE_SECONDS = 180
DISCONNECTED_GRACE_SECONDS = 120
SOFT_RETRY_INTERVAL_SECONDS = 180
WLAN_PATH = Path("/sys/class/net/wlan0")
REBOOT_GUARD = Path("/opt/curnt/private/network_watchdog_reboot.json")
REBOOT_GUARD_SECONDS = 3600


def _run(*args: str, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, "LC_ALL": "C", "LANG": "C"})


def _raspberry_pi() -> bool:
    """Use CURNT's single platform resolver instead of rereading platform.json."""
    return supports_local_pi_hardware()


def _wired_online() -> bool:
    result = _run("nmcli", "-t", "-f", "TYPE,STATE", "device", "status")
    return result.returncode == 0 and any(
        line in {"ethernet:connected", "ethernet:connected (externally)"}
        for line in result.stdout.splitlines()
    )


def _wifi_online() -> bool:
    """Return true when wlan0 has usable local IPv4 routing.

    Do not use NetworkManager's human-readable STATE strings as product
    truth: they vary by version/localisation and can transiently disagree
    with the kernel while an already usable connection exists.
    """
    if not WLAN_PATH.exists():
        return False

    address = _run("ip", "-4", "-o", "addr", "show", "dev", "wlan0", timeout=10)
    if address.returncode or not any(" inet " in line for line in address.stdout.splitlines()):
        return False

    # The query is already restricted to wlan0. iproute2 may therefore omit
    # the redundant "dev wlan0" token from its output (as Debian 13 does).
    # A successful, non-empty default-route result is sufficient here.
    route = _run("ip", "-4", "route", "show", "default", "dev", "wlan0", timeout=10)
    return route.returncode == 0 and any(
        line.strip().startswith("default ")
        for line in route.stdout.splitlines()
    )


def _soft_recover() -> None:
    LOG.warning("wlan0 ist vorhanden, aber offline; NetworkManager-Reconnect wird versucht.")
    result = _run("nmcli", "device", "connect", "wlan0", timeout=45)
    if result.returncode:
        LOG.warning("NetworkManager-Reconnect fehlgeschlagen: %s", result.stderr.strip())


def _controlled_reboot(reason: str) -> bool:
    # Never turn a persistent Wi-Fi/SDIO fault into an endless headless reboot
    # loop. One automatic reboot per hour is enough to recover a transient
    # driver loss; afterwards the recovery service/diagnostics stay alive.
    now = time.time()
    try:
        if REBOOT_GUARD.is_file():
            import json
            previous = json.loads(REBOOT_GUARD.read_text(encoding="utf-8"))
            if now - float(previous.get("time", 0)) < REBOOT_GUARD_SECONDS:
                LOG.critical("%s; automatischer Neustart unterdrückt (Reboot-Schutz aktiv).", reason)
                return False
        REBOOT_GUARD.parent.mkdir(parents=True, exist_ok=True)
        temporary = REBOOT_GUARD.with_suffix(".tmp")
        temporary.write_text(__import__("json").dumps({"time": now, "reason": reason}) + "\n", encoding="utf-8")
        os.replace(temporary, REBOOT_GUARD)
    except (OSError, ValueError, TypeError):
        LOG.exception("Reboot-Schutzstatus konnte nicht gespeichert werden; kein automatischer Reboot.")
        return False
    LOG.critical("%s; einmaliger kontrollierter Neustart wird ausgelöst.", reason)
    try:
        _run("systemctl", "reboot", "--message=CURNT network watchdog: " + reason, timeout=10)
        return True
    except (subprocess.TimeoutExpired, OSError) as error:
        LOG.error("Neustart konnte nicht ausgelöst werden: %s", error)
        return False


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not _raspberry_pi() or shutil.which("nmcli") is None:
        LOG.info("Kein Raspberry-Pi/NetworkManager-System; Laufzeit-WLAN-Wächter bleibt inaktiv.")
        return 0

    missing_since: float | None = None
    offline_since: float | None = None
    seen_wlan = WLAN_PATH.exists()
    last_soft_retry = 0.0
    started_at = time.monotonic()
    startup_complete = False
    LOG.info(
        "Laufzeit-WLAN-Wächter aktiv (startup_grace=%ss, missing_grace=%ss, offline_grace=%ss).",
        STARTUP_GRACE_SECONDS, MISSING_GRACE_SECONDS, DISCONNECTED_GRACE_SECONDS,
    )

    while True:
        now = time.monotonic()
        if WLAN_PATH.exists():
            seen_wlan = True

        # During normal boot systemd can start this service a few seconds before
        # DHCP/default-route setup is complete. A usable network ends the startup
        # grace immediately; otherwise recovery accounting starts only after the
        # grace period, so normal boot is never logged as an outage.
        if not startup_complete:
            if _wired_online() or _wifi_online():
                startup_complete = True
            elif now - started_at < STARTUP_GRACE_SECONDS:
                time.sleep(POLL_SECONDS)
                continue
            else:
                startup_complete = True
                LOG.info("Startup-Karenz beendet; Laufzeit-Netzwerküberwachung ist scharf.")

        if _wired_online():
            missing_since = offline_since = None
            time.sleep(POLL_SECONDS)
            continue

        if not WLAN_PATH.exists():
            offline_since = None
            if not seen_wlan:
                time.sleep(POLL_SECONDS)
                continue
            if missing_since is None:
                missing_since = now
                LOG.error("wlan0 ist aus /sys/class/net verschwunden; beobachte auf spontane Rückkehr.")
            elif now - missing_since >= MISSING_GRACE_SECONDS:
                if _controlled_reboot("wlan0 blieb nach Treiber-/SDIO-Ausfall verschwunden"):
                    return 0
                # Keep the watchdog alive and observable instead of rebooting
                # forever. Re-arm local accounting while the guard is active.
                missing_since = now
            time.sleep(POLL_SECONDS)
            continue

        if missing_since is not None:
            LOG.info("wlan0 ist ohne Neustart zurückgekehrt.")
        missing_since = None

        if _wifi_online():
            if offline_since is not None:
                LOG.info("WLAN-Verbindung wieder betriebsbereit.")
            offline_since = None
        else:
            if offline_since is None:
                offline_since = now
                LOG.warning("WLAN-Verbindung ist offline; NetworkManager erhält zunächst Zeit zur Selbstheilung.")
            elif now - offline_since >= DISCONNECTED_GRACE_SECONDS and now - last_soft_retry >= SOFT_RETRY_INTERVAL_SECONDS:
                _soft_recover()
                last_soft_retry = now
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
