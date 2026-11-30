#!/usr/bin/env python3
from pathlib import Path
import re
root = Path(__file__).resolve().parents[1]
release = (root / "VERSION").read_text(encoding="utf-8").strip()
version_py = (root / "curnt" / "version.py").read_text(encoding="utf-8")
m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', version_py, re.M)
assert m, "curnt.version.VERSION missing"
assert release == m.group(1), f"release version mismatch: VERSION={release!r}, curnt.version.VERSION={m.group(1)!r}"
assert root.name == f"curnt-{release}", f"release directory mismatch: {root.name!r} != curnt-{release!r}"
print(f"rc65 release version contract: ok ({release})")
