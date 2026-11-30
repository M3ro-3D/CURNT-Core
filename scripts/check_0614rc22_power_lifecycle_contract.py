#!/usr/bin/env python3
from pathlib import Path

root=Path(__file__).resolve().parents[1]
src=(root/'firmware/esphome/components/curnt_core/curnt_runtime.cpp').read_text()
ver=(root/'curnt/version.py').read_text()
assert 'VERSION = "0.6.14"' in ver

# Contract-level source guards: these are deliberately semantic invariants,
# not a claim that ESP hardware has been compiled or exercised here.
assert 'if (meta.hardwareOverride || lastRefreshAt == 0) return true;' in src
assert '!appliedFrameThisBoot || lastRefreshAt == 0' not in src
assert 'local bitmap discarded; master remains truth' in src
assert 'sleepReason="refresh_gate"' in src
assert 'const bool exactNightBoundary = sleepReason == "night_mode" || sleepReason == "night_boundary";' in src
assert 'if (seconds < 1) seconds = 1;' in src
assert 'if (!maintenanceMode) stopSetupWebServer();' in src
assert 'setupServer.stop();' in src
assert 'Maintenance webserver:' in src
assert 'stale local pending cleared' in src
assert 'maintenanceGateWaiting' in src
assert 'freshTruthBeforePending && !resyncRequested) armFreshTruthBeforePending("retry")' not in src[src.index('void curnt_runtime_loop()'):]

# Tiny executable model of the intended battery contract.
def wake(current, desired, now, last_refresh, min_refresh, night_end=None):
    if night_end is not None and now < night_end:
        return {'apply': None, 'sleep_until': night_end, 'reason': 'night_mode'}
    if desired == current:
        return {'apply': None, 'sleep_until': None, 'reason': 'unchanged'}
    eligible=last_refresh + min_refresh
    if now < eligible:
        return {'apply': None, 'sleep_until': eligible, 'reason': 'refresh_gate'}
    return {'apply': desired, 'sleep_until': None, 'reason': 'apply'}

# A stale desired seen during cooldown is never replayed: next wake asks master again.
r=wake('X','A',100,90,180); assert r['reason']=='refresh_gate' and r['apply'] is None
r=wake('X','C',270,90,180); assert r['reason']=='apply' and r['apply']=='C'
# Night end is an exact deadline, including a sub-minute remainder.
r=wake('X','C',21599,0,180,night_end=21600); assert r['sleep_until']==21600
# Unchanged desired completes without a refresh.
r=wake('C','C',300,270,180); assert r['reason']=='unchanged'

print('rc22 power lifecycle contract: ok')
