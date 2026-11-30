#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import subprocess

from curnt.config import load_config
from curnt.gen2.context import local_effective_data
from curnt.services.data import timezone
from curnt.services.backlight import parse_time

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
    target = parse_time('00:00' if is_core() else str(display.get('night_end', '00:00')))
    if not _within_window(now, target):
        return 0
    today = now.date().isoformat()
    try:
        if STATE_FILE.read_text(encoding='utf-8').strip() == today:
            return 0
    except FileNotFoundError:
        pass
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(today + '\n', encoding='utf-8')
    subprocess.run(['/usr/bin/systemctl', 'reboot'], check=False)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
