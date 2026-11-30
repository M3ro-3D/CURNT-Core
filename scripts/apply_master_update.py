#!/usr/bin/env python3
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from curnt.update_release import install_latest

REQUEST = ROOT / "private" / "update_request"
RESULT = ROOT / "private" / "update_result"
try:
    REQUEST.unlink(missing_ok=True)
    message = install_latest()
    RESULT.write_text("ok\n" + message + "\n", encoding="utf-8")
except Exception as exc:
    RESULT.write_text("error\n" + str(exc) + "\n", encoding="utf-8")
    os.chmod(RESULT, 0o644)
    raise
else:
    os.chmod(RESULT, 0o644)
