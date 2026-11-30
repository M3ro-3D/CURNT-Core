#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
ui=(root/'curnt/web_setup_aux_views.py').read_text()
ver=(root/'curnt/version.py').read_text()
assert 'VERSION = "0.6.14"' in ver
assert '("Wake-Ursache", ndv(boot.get("wake_cause")))' in ui
print("rc19 ESP lifecycle master contract: ok")
