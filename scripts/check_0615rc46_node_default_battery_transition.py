#!/usr/bin/env python3
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from curnt.battery_history import transition_activity

view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
assert 'if not selected_device.local and active_page in {"start", "system", "apps"}:\n        active_page = "diagnostics"' in view
assert "return f'/diagnostics?device={device}'" in view
assert "return f'/?page=start&device={device}'" in view

# A one-sample ADC sag that recovers close to the previous estimate must not
# become a fake battery level.  The next real transition spans the stable 91%
# interval rather than starting at the spurious 84% sample.
rows=[
 {'timestamp':0,'estimated_battery_percent':91,'wake_count':0,'refresh_count':0,'awake_seconds':0},
 {'timestamp':3600,'estimated_battery_percent':84,'wake_count':6,'refresh_count':2,'awake_seconds':240},
 {'timestamp':7200,'estimated_battery_percent':90,'wake_count':12,'refresh_count':5,'awake_seconds':420},
]
a=transition_activity(rows)
assert a[1] is None, a
assert a[2] is not None, a
assert a[2]['elapsed_seconds']==7200, a
assert a[2]['wake_count']==12 and a[2]['refresh_count']==5 and a[2]['awake_seconds']==420, a

# Real sustained/progressive discharge remains a transition.
rows2=[
 {'timestamp':0,'estimated_battery_percent':91,'wake_count':0,'refresh_count':0,'awake_seconds':0},
 {'timestamp':3600,'estimated_battery_percent':84,'wake_count':6,'refresh_count':2,'awake_seconds':240},
 {'timestamp':7200,'estimated_battery_percent':83,'wake_count':12,'refresh_count':5,'awake_seconds':420},
]
b=transition_activity(rows2)
assert b[1] is not None and b[1]['elapsed_seconds']==3600, b
assert b[2] is not None and b[2]['elapsed_seconds']==3600, b
print('OK rc46 node default + battery transient accounting')
