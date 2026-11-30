#!/usr/bin/env bash
# Read-only release candidate gate: no installation or hardware interaction.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
python scripts/check_rc8_release_preflight.py
python scripts/check_rc8_runtime_smoke.py
# The browser tests can leave child descriptors open; isolate and bound the test run.
python - <<'PY'
import os, pathlib, signal, subprocess, sys, tempfile
with tempfile.TemporaryFile(mode='w+t') as log:
    proc = subprocess.Popen([sys.executable, '-m', 'pytest', '-q', 'tests'],
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        status = proc.wait(timeout=55)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        status = 124
        print("FAIL: pytest did not exit after 55 seconds; output follows (test summary alone is not a clean process exit)", flush=True)
    log.seek(0)
    print(log.read(), end='', flush=True)
    if status:
        raise SystemExit(status)
PY
printf 'PASS: read-only candidate gate; browser HTTP and hardware still unverified\n'
