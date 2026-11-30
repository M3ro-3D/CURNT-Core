#!/usr/bin/env bash
# Run the full regression suite with isolated output and a bounded process exit.
# Browser descendants may inherit output descriptors; a pytest summary is not an exit code.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
python - <<'PY'
import os
import signal
import subprocess
import sys
import tempfile

with tempfile.TemporaryFile(mode='w+t') as log:
    proc = subprocess.Popen([sys.executable, '-m', 'pytest', '-q', 'tests'],
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        status = proc.wait(timeout=55)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        status = 124
        print('FAIL: pytest process did not exit within 55 seconds', flush=True)
    log.seek(0)
    print(log.read(), end='', flush=True)
    raise SystemExit(status)
PY
