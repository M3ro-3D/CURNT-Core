from __future__ import annotations

import importlib
from pathlib import Path

from curnt.config import load_config
from curnt.gen2.context import local_effective_data
from curnt.services.ha_websocket import HomeAssistantClient
from curnt.features import home_assistant_enabled


def result(label: str, ok: bool, detail: str = "") -> bool:
    print(f"[{'OK' if ok else 'FEHLER'}] {label}" + (f": {detail}" if detail else ""))
    return ok


def main() -> int:
    passed = True
    try:
        config = load_config()
        config.data = local_effective_data(config)
        passed &= result("Konfiguration", True, str(config.path))
    except Exception as exc:
        result("Konfiguration", False, str(exc))
        return 1

    for path in (Path("/opt/curnt/private"), Path("/opt/curnt/cache")):
        passed &= result(f"Verzeichnis {path}", path.exists() and path.is_dir())

    display_cfg = config.section("display")
    typography = config.section("typography")
    regular_fonts = [typography.get("regular"), typography.get("fallback_regular")]
    bold_fonts = [typography.get("bold"), typography.get("fallback_bold")]
    passed &= result("Mindestens ein regulärer Font", any(Path(str(p)).exists() for p in regular_fonts if p))
    passed &= result("Mindestens ein fetter Font", any(Path(str(p)).exists() for p in bold_fonts if p))

    if home_assistant_enabled(config.data):
        ha_cfg = config.section("home_assistant")
        client = HomeAssistantClient(str(ha_cfg["url"]), str(ha_cfg["token"]), 2)
        client.start()
        ready = client.wait_ready(20)
        passed &= result("Home-Automation-WebSocket", ready,
                         f"{len(client.snapshot())} Zustände" if ready else "keine Verbindung")
        client.stop()

    try:
        from curnt.display import resolve_display_profile
        importlib.import_module(resolve_display_profile(display_cfg).driver)
        result("ePaper-Treibermodul", True)
    except Exception as exc:
        result("ePaper-Treibermodul", False, str(exc))
        passed = False

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
