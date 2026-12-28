#!/usr/bin/env python3
"""Systemd worker for the master updater. Reboot only after successful installation."""
from pathlib import Path
import logging
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from curnt.update_release import install_latest
from curnt import master_update_status as status
from curnt.atomic_io import atomic_write_text


def apply(private: Path) -> None:
    marker = private / "update_request"
    result = private / "update_result"
    request = marker.read_text().strip()
    state = status.read(private)
    # Legacy/manual markers have no browser continuation, but still get automatic reboot.
    if not state or state.get("request") != request:
        import time
        state = {"phase": "queued", "boot": status.boot_id(), "created": time.time()}
    marker.unlink(missing_ok=True)
    def progress(phase, target):
        status.worker_phase(private, state, phase, target)
    try:
        message = install_latest(progress=progress)
        atomic_write_text(result, "ok\n" + message + "\n", mode=0o644, preserve_owner=True)
        if state.get("phase") == "installing":
            status.worker_phase(private, state, "rebooting")
            subprocess.run(["/bin/systemctl", "--no-block", "reboot"], check=True)
        else:
            status.worker_phase(private, state, "current")
    except Exception as exc:
        was_installing = state.get("phase") in {"installing", "rebooting"}
        atomic_write_text(result, "error\n" + str(exc) + "\n", mode=0o644, preserve_owner=True)
        status.worker_phase(private, state, "error")
        # Never reboot or start the application against a possibly partial install.
        # Best effort: bring back just the web configuration service and update path.
        if was_installing:
            try:
                subprocess.run(["/bin/systemctl", "--no-block", "start", "curnt-config.service", "curnt-update.path"], check=True)
            except (OSError, subprocess.SubprocessError):
                logging.exception("Update: Konfigurationsoberfläche konnte nicht wieder gestartet werden")
        raise


if __name__ == "__main__":
    apply(ROOT / "private")
