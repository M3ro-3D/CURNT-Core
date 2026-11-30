#!/usr/bin/env python3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
helper = (root / 'scripts/configure_addressable_led_system.py').read_text()
unit = (root / 'systemd/curnt-lighting.service').read_text()
install = (root / 'scripts/install.sh').read_text()

# Headless/no-lighting is a true no-op for host PWM/audio ownership.
assert 'if not enabled:' in helper
assert 'return 0' in helper.split('if not enabled:', 1)[1].split('if not args.runtime:', 1)[0]
assert 'BLACKLIST_PATH.unlink' not in helper
assert '_ensure_blacklist_for_curnt_lighting()' in helper
assert '_unload_audio()' in helper

# The hardware daemon remains gated before runtime audio preparation or daemon start.
assert 'ExecCondition=/opt/curnt/venv/bin/python /opt/curnt/scripts/node_has_addressable_lighting.py' in unit
assert unit.index('ExecCondition=') < unit.index('ExecStartPre=') < unit.index('ExecStart=')

# Installer may invoke the node-aware helper, but the helper itself owns the decision.
assert 'scripts/configure_addressable_led_system.py' in install

print('OK rc7 headless PWM/audio ownership contract')
