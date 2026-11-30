#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
s=(root/'firmware/esphome/components/curnt_core/curnt_runtime.cpp').read_text()
ver=(root/'curnt/version.py').read_text()
assert 'VERSION = "0.6.14"' in ver
accepted=s.split('if (resyncRequested && (r["resync_accepted"] | false))',1)[1].split('#if defined(CURNT_STANDALONE_BUILD)',1)[0]
assert 'resyncRequested = false' not in accepted and 'resyncId = ""' not in accepted
fresh=s.split('static void markFreshFrameReceived() {',1)[1].split('static bool cachedPendingMayApply',1)[0]
assert 'freshTruthBeforePending = false' in fresh
assert 'resyncRequested = false' not in fresh and 'resyncId = ""' not in fresh
pull=s.split('static bool pullDesiredFrame()',1)[1].split('static void announceSleep()',1)[0]
unchanged=pull.split('if (!changed) {',1)[1]
assert ('resyncRequested=false' in unchanged or 'resyncRequested = false' in unchanged)
assert ('resyncId=""' in unchanged or 'resyncId = ""' in unchanged)
assert 'freshness_complete=1' in s
assert 'static bool desiredWorkInFlight()' in s
assert '!desiredWorkInFlight() && (nextPullAtMs' in s
assert s.count('batteryOperation && deepSleepEnabled && !desiredWorkInFlight()') >= 2
print('rc21/esp45 resync lifecycle contract: ok')
