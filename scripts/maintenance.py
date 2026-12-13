#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import subprocess

from curnt.config import load_config
from curnt.gen2.context import local_effective_data
from curnt.services.data import timezone
from curnt.services.backlight import parse_time
from curnt.time_windows import recent_night_end, night_ends_today, night_window_status

STATE_DIR = Path('/var/lib/curnt')
STATE_FILE = STATE_DIR / 'last_daily_reboot'


def _within_window(now: datetime, target, minutes: int = 10) -> bool:
    target_dt = now.replace(hour=target.hour, minute=target.minute, second=0, microsecond=0)
    if now < target_dt:
        return False
    return now < target_dt + timedelta(minutes=minutes)


def main() -> int:
    """Run local maintenance only.

    CURNT-Multi Generation 2 deliberately performs no reachability/status/
    metadata polling here. Nodes reopen conversations themselves with HELLO;
    software rollout is an explicit authenticated state/action path.
    """
    config = load_config(require_credentials=False)
    config.data = local_effective_data(config)
    system = config.section('system')
    if not bool(system.get('daily_reboot_enabled', True)):
        return 0
    display = config.section('display')
    tz = timezone(str(config.get('local', 'timezone', 'Europe/Berlin')))
    now = datetime.now(tz)
    from curnt.edition import is_core
    core = is_core()
    boundary = None if core else recent_night_end(config.data, now)
    if boundary is None:
        # Never reboot at the weekday time during an active weekend night.
        # If today's schedule has no night, retain the established daily check.
        if not core and (night_ends_today(config.data, now) or night_window_status(config.data, now).active):
            return 0
        target = parse_time('00:00' if core else str(display.get('night_end', '00:00')))
        if not _within_window(now, target):
            return 0
    today = (boundary or now).date().isoformat()
    try:
        if STATE_FILE.read_text(encoding='utf-8').strip() == today:
            return 0
    except FileNotFoundError:
        pass
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(today + '\n', encoding='utf-8')
    try:
        result = subprocess.run(['/usr/bin/systemctl', 'reboot'], check=False)
    except OSError:
        STATE_FILE.unlink(missing_ok=True)
        raise
    if result.returncode:
        # Do not consume the daily maintenance opportunity on a failed request.
        STATE_FILE.unlink(missing_ok=True)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
