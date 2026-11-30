from __future__ import annotations

from pathlib import Path
from zoneinfo import available_timezones

from curnt.atomic_io import atomic_write_text


def request_system_timezone(timezone_name: str, config_path: Path) -> None:
    """Queue a privileged OS timezone change through CURNT's systemd path."""
    timezone_name = str(timezone_name).strip()
    if timezone_name not in available_timezones():
        raise ValueError("Ungültige Systemzeitzone.")
    request_path = Path(config_path).with_name("timezone_request")
    atomic_write_text(request_path, timezone_name + "\n", mode=0o600, preserve_owner=True)
