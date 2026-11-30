from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from curnt.configuration.migration import migrate_config
from curnt.configuration.validation import raise_for_errors, validate_config

PUBLIC_CONFIG = Path("/opt/curnt/config.public.toml")
PRIVATE_CONFIG = Path("/opt/curnt/private/config.toml")


def _merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


class Config:
    def __init__(self, data: dict[str, Any], private_path: Path):
        self.data = data
        self.path = private_path

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.data.get(name, {}))

    def get(self, section: str, key: str, default: Any = None) -> Any:
        return self.data.get(section, {}).get(key, default)


def load_config(path: str | Path | None = None, *, require_credentials: bool = True) -> Config:
    private_path = Path(path or os.environ.get("CURNT_PRIVATE_CONFIG", PRIVATE_CONFIG))
    public_path = Path(os.environ.get("CURNT_PUBLIC_CONFIG", PUBLIC_CONFIG))
    if not public_path.exists():
        raise FileNotFoundError(f"Öffentliche Programmkonfiguration fehlt: {public_path}")
    if not private_path.exists():
        raise FileNotFoundError(
            f"Lokale private Konfiguration fehlt: {private_path}. "
            "Bitte die lokale Konfigurationsseite auf Port 8080 öffnen."
        )
    with public_path.open("rb") as handle:
        public = tomllib.load(handle)
    with private_path.open("rb") as handle:
        private = tomllib.load(handle)
    data = migrate_config(_merge(public, private))
    raise_for_errors(validate_config(data, require_credentials=require_credentials))
    return Config(data, private_path)
