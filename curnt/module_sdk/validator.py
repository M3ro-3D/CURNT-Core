from __future__ import annotations

import re
import tempfile
import tomllib
from pathlib import Path, PurePosixPath
from typing import Any

from .bundle import parse_text_bundle
from .models import (
    ConfigField, DeclarativeModuleManifest, LayoutElement, ModuleValidationResult,
    RemoteAsset, PreviewEntity, LedStateRule, ModuleNotification, RelevanceRule,
)

MODULE_ID = re.compile(r"^[a-z][a-z0-9_]{2,47}$")
TEMPLATE_ALIAS = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
TEMPLATE_TOKEN = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")
VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?$")
SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
ALLOWED_ROOT_FILES = {"module.toml", "README.md", "LICENSE", "icon.svg"}
ALLOWED_ELEMENT_TYPES = {"title", "text", "entity_value", "row", "divider", "spacer", "container", "group", "image", "list"}
ALLOWED_FIELD_TYPES = {"text", "number", "boolean", "select", "entity"}
ALLOWED_ALIGNMENTS = {"left", "center", "right", "stretch"}
ALLOWED_DIRECTIONS = {"vertical", "horizontal"}
ALLOWED_JUSTIFY = {"start", "center", "end", "space_between"}
ALLOWED_ROLES = {"", "hero", "title", "heading", "body", "small", "caption"}
ALLOWED_IMAGE_FITS = {"contain", "cover"}
ALLOWED_IMAGE_SUFFIXES = {".svg", ".png"}
ALLOWED_FORMATS = {"", "percent", "temperature", "datetime_short", "date_short", "time_short"}
ALLOWED_NOTIFICATION_KINDS = {"warning", "message", "info"}
ALLOWED_RELEVANCE_OPERATORS = {"eq", "ne", "gt", "gte", "lt", "lte"}
ALLOWED_LED_EFFECTS = {"", "blue_pulse", "red_breathe", "green_data", "cyan_run", "flux_capacitor", "warp_core", "solid_red", "solid_yellow", "solid_green", "solid_blue", "solid_white"}
FORBIDDEN_SUFFIXES = {".py", ".pyc", ".pyo", ".so", ".sh", ".js", ".html"}
FORBIDDEN_KEYS = {"command", "shell", "exec", "eval", "python", "url", "http", "script"}

TRANSFORM_NAME = re.compile(r"^[a-z_]+(?::.*)?$")
ITEM_FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*(?:(?:\.[A-Za-z_][A-Za-z0-9_-]*)|(?:\[\d{1,4}\])){0,31}$")
ALLOWED_SIMPLE_TRANSFORMS = {"strip", "upper", "lower"}


def _mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _asset_template_valid(value: str) -> bool:
    value = str(value or "").strip()
    if not value.startswith("assets/") or "\\" in value or value.startswith("/"):
        return False
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return False
    scrubbed = TEMPLATE_TOKEN.sub("asset", value)
    if "{" in scrubbed or "}" in scrubbed:
        return False
    return Path(scrubbed).suffix.lower() in ALLOWED_IMAGE_SUFFIXES


def _asset_static_exists(root: Path, value: str, remote_targets: set[str] | None = None) -> bool:
    if TEMPLATE_TOKEN.search(value):
        return True
    if remote_targets and value in remote_targets:
        return True
    try:
        target = (root / value).resolve()
        assets_root = (root / "assets").resolve()
        return target.is_relative_to(assets_root) and target.is_file()
    except (OSError, ValueError):
        return False


def validate_module_directory(path: Path) -> ModuleValidationResult:
    result = ModuleValidationResult()
    path = path.resolve()
    manifest_path = path / "module.toml"
    if not manifest_path.is_file():
        result.add("module.toml", "Manifest fehlt.")
        return result
    for item in path.rglob("*"):
        if item.is_symlink():
            result.add(str(item.relative_to(path)), "Symlinks sind nicht erlaubt.")
        if item.is_file():
            rel = item.relative_to(path)
            if len(rel.parts) > 3:
                result.add(str(rel), "Verzeichnistiefe ist zu groß.")
            if item.suffix.lower() in FORBIDDEN_SUFFIXES:
                result.add(str(rel), "Ausführbarer Code ist in deklarativen Modulen nicht erlaubt.")
            if rel.parts[0] not in ALLOWED_ROOT_FILES and rel.parts[0] not in {"assets", "locales"}:
                result.add(str(rel), "Datei ist im deklarativen Modulformat nicht erlaubt.")
            if item.stat().st_size > 256_000:
                result.add(str(rel), "Datei ist größer als 256 KB.")
    try:
        data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as error:
        result.add("module.toml", f"TOML kann nicht gelesen werden: {error}")
        return result
    module = _mapping(data.get("module"))
    module_id = str(module.get("id", ""))
    if not MODULE_ID.fullmatch(module_id):
        result.add("module.id", "Muss mit einem Kleinbuchstaben beginnen und 3–48 Zeichen aus a-z, 0-9 und _ enthalten.")
    name = str(module.get("name", "")).strip()
    description = str(module.get("description", "")).strip()
    version = str(module.get("version", ""))
    if not name or len(name) > 80:
        result.add("module.name", "Name fehlt oder ist länger als 80 Zeichen.")
    if not description or len(description) > 300:
        result.add("module.description", "Beschreibung fehlt oder ist länger als 300 Zeichen.")
    if not VERSION.fullmatch(version):
        result.add("module.version", "Semantische Version wie 1.0.0 erwartet.")
    api_version = int(module.get("api_version", 0) or 0)
    if api_version not in {1, 2}:
        result.add("module.api_version", "Diese CURNT-Version unterstützt API-Version 1 und 2.")
    stage = str(module.get("stage", ""))
    if stage != "declarative":
        result.add("module.stage", "Normal importierbare Module müssen stage = declarative verwenden.")

    remote_assets: list[RemoteAsset] = []
    remote_targets: set[str] = set()
    remote_ids: set[str] = set()
    raw_remote_assets = _list(_mapping(data.get("assets")).get("remote"))
    if len(raw_remote_assets) > 128:
        result.add("assets.remote", "Ein Modul darf höchstens 128 Remote-Assets deklarieren.")
    for index, raw in enumerate(raw_remote_assets[:128]):
        asset_entry = _mapping(raw)
        prefix = f"assets.remote[{index}]"
        asset_id = str(asset_entry.get("id", "")).strip()
        url = str(asset_entry.get("url", "")).strip()
        target = str(asset_entry.get("target", "")).strip().replace("\\", "/")
        digest = str(asset_entry.get("sha256", "")).strip().lower()
        if not MODULE_ID.fullmatch(asset_id):
            result.add(f"{prefix}.id", "Remote-Asset-ID muss dem Modul-ID-Schema entsprechen.")
        if asset_id in remote_ids:
            result.add(f"{prefix}.id", "Remote-Asset-ID ist doppelt.")
        remote_ids.add(asset_id)
        if not url.startswith("https://") or any(ch.isspace() for ch in url):
            result.add(f"{prefix}.url", "Remote-Assets benötigen eine HTTPS-URL.")
        target_path = PurePosixPath(target)
        if (not target or target_path.is_absolute() or ".." in target_path.parts or "." in target_path.parts
                or len(target_path.parts) > 2 or target_path.suffix.lower() not in ALLOWED_IMAGE_SUFFIXES):
            result.add(f"{prefix}.target", "target muss ein relativer SVG/PNG-Pfad unter assets/ mit höchstens zwei Ebenen sein.")
        local_ref = f"assets/{target}" if target else ""
        if local_ref in remote_targets:
            result.add(f"{prefix}.target", "Remote-Asset-Ziel ist doppelt.")
        remote_targets.add(local_ref)
        if not SHA256.fullmatch(digest):
            result.add(f"{prefix}.sha256", "sha256 muss ein vollständiger SHA-256-Hash mit 64 Hex-Zeichen sein.")
        remote_assets.append(RemoteAsset(id=asset_id, url=url, target=target, sha256=digest))

    config_fields: list[ConfigField] = []
    seen_fields: set[str] = set()
    for index, raw in enumerate(_list(_mapping(data.get("config")).get("fields"))):
        field = _mapping(raw)
        key = str(field.get("key", ""))
        field_type = str(field.get("type", ""))
        if not MODULE_ID.fullmatch(key):
            result.add(f"config.fields[{index}].key", "Ungültiger Feldschlüssel.")
        if key in seen_fields:
            result.add(f"config.fields[{index}].key", "Feldschlüssel ist doppelt.")
        seen_fields.add(key)
        if field_type not in ALLOWED_FIELD_TYPES:
            result.add(f"config.fields[{index}].type", "Nicht unterstützter Feldtyp.")
        options = tuple(str(x) for x in _list(field.get("options")))
        config_fields.append(ConfigField(
            key=key,
            label=str(field.get("label", key)),
            type=field_type,
            required=bool(field.get("required", False)),
            description=str(field.get("description", "")),
            default=field.get("default"),
            entity_domain=str(field.get("entity_domain", "")),
            options=options,
        ))

    # Optional deterministic preview/test fixture. It is used only by explicit
    # web previews; runtime rendering never substitutes these values.
    preview = _mapping(data.get("preview"))
    preview_entities: list[PreviewEntity] = []
    raw_preview_entities = _list(preview.get("entities"))
    if len(raw_preview_entities) > 32:
        result.add("preview.entities", "Preview darf höchstens 32 Entities enthalten.")
    for index, raw in enumerate(raw_preview_entities[:32]):
        item = _mapping(raw)
        entity_id = str(item.get("id", item.get("entity_id", ""))).strip()
        if not re.fullmatch(r"[a-z_][a-z0-9_]*\.[a-z0-9_]+", entity_id):
            result.add(f"preview.entities[{index}].id", "Ungültige Home-Assistant-Entity-ID für Preview.")
            continue
        attrs = _mapping(item.get("attributes"))
        if len(attrs) > 32:
            result.add(f"preview.entities[{index}].attributes", "Preview-Entity darf höchstens 32 Attribute enthalten.")
        safe_attrs: list[tuple[str, Any]] = []
        for key, value in list(attrs.items())[:32]:
            key = str(key)
            if not ITEM_FIELD.fullmatch(key):
                result.add(f"preview.entities[{index}].attributes.{key}", "Preview-Attribut benötigt einen einfachen Bezeichner.")
                continue
            if isinstance(value, dict):
                result.add(f"preview.entities[{index}].attributes.{key}", "Verschachtelte Preview-Objekte sind nicht erlaubt.")
                continue
            if isinstance(value, list) and len(value) > 20:
                result.add(f"preview.entities[{index}].attributes.{key}", "Preview-Listen dürfen höchstens 20 Einträge enthalten.")
                continue
            safe_attrs.append((key, value))
        preview_entities.append(PreviewEntity(entity_id=entity_id, state=item.get("state", ""), attributes=tuple(safe_attrs)))
    preview_config_map = _mapping(preview.get("config"))
    preview_config: list[tuple[str, Any]] = []
    for key, value in list(preview_config_map.items())[:64]:
        key = str(key)
        if key not in seen_fields:
            result.add(f"preview.config.{key}", "Preview-Config darf nur deklarierte config.fields setzen.")
            continue
        if isinstance(value, (dict, list, tuple)):
            result.add(f"preview.config.{key}", "Preview-Configwerte müssen Skalare sein.")
            continue
        preview_config.append((key, value))

    compatibility = _mapping(data.get("compatibility"))
    compatibility_min_curnt = str(compatibility.get("min_curnt", "")).strip()
    if compatibility_min_curnt and not VERSION.fullmatch(compatibility_min_curnt):
        result.add("compatibility.min_curnt", "min_curnt muss eine semantische CURNT-Version sein.")
    elif compatibility_min_curnt:
        from curnt.version import VERSION as CURNT_VERSION
        def _release_tuple(value: str) -> tuple[int, int, int]:
            match = re.match(r"^(\d+)\.(\d+)\.(\d+)", str(value))
            return tuple(int(part) for part in match.groups()) if match else (0, 0, 0)
        if _release_tuple(CURNT_VERSION) < _release_tuple(compatibility_min_curnt):
            result.add("compatibility.min_curnt", f"Dieses Modul benötigt mindestens CURNT {compatibility_min_curnt}.")

    def parse_elements(raw_elements: list[Any], path_prefix: str, depth: int = 0) -> list[LayoutElement]:
        elements: list[LayoutElement] = []
        if depth > 6:
            result.add(path_prefix, "Layout darf höchstens 6 Ebenen tief verschachtelt sein.")
            return elements
        for index, raw in enumerate(raw_elements):
            element = _mapping(raw)
            item_path = f"{path_prefix}[{index}]"
            kind = str(element.get("type", ""))
            if kind not in ALLOWED_ELEMENT_TYPES:
                result.add(f"{item_path}.type", "Nicht unterstützter Layoutbaustein.")
            for key in element:
                if str(key).lower() in FORBIDDEN_KEYS:
                    result.add(f"{item_path}.{key}", "Nicht erlaubte Funktion im deklarativen Modul.")

            source = str(element.get("source", ""))
            if source and not (source.startswith("config.") or source.startswith("entity.") or source.startswith("literal.")):
                result.add(f"{item_path}.source", "Quelle muss config.*, entity.* oder literal.* sein.")

            raw_map = element.get("map")
            value_map: list[tuple[str, str]] = []
            if raw_map is not None:
                if not isinstance(raw_map, dict):
                    result.add(f"{item_path}.map", "map muss eine statische TOML-Lookup-Tabelle sein.")
                else:
                    if len(raw_map) > 256:
                        result.add(f"{item_path}.map", "map darf höchstens 256 Einträge enthalten.")
                    for raw_key, raw_value in list(raw_map.items())[:256]:
                        key = str(raw_key)
                        if not key or len(key) > 128:
                            result.add(f"{item_path}.map", "map-Keys müssen 1–128 Zeichen lang sein.")
                            continue
                        if isinstance(raw_value, (dict, list, tuple)) or raw_value is None:
                            result.add(f"{item_path}.map.{key}", "map-Werte müssen statische Skalare sein.")
                            continue
                        value = str(raw_value)
                        if len(value) > 512:
                            result.add(f"{item_path}.map.{key}", "map-Werte dürfen höchstens 512 Zeichen lang sein.")
                            continue
                        value_map.append((key, value))
                if not source:
                    result.add(f"{item_path}.map", "map benötigt eine normale source.")
                if kind not in {"title", "text", "entity_value", "row"}:
                    result.add(f"{item_path}.map", "map ist nur für deklarative Textwerte erlaubt.")

            raw_transforms = element.get("transform", element.get("transforms", []))
            if isinstance(raw_transforms, str):
                raw_transforms = [raw_transforms]
            transforms: list[str] = []
            if raw_transforms not in (None, []) and not isinstance(raw_transforms, list):
                result.add(f"{item_path}.transform", "transform muss eine Zeichenkette oder Liste statischer Transformationen sein.")
                raw_transforms = []
            if len(raw_transforms or []) > 8:
                result.add(f"{item_path}.transform", "Höchstens 8 Transformationen pro Element sind erlaubt.")
            for transform in list(raw_transforms or [])[:8]:
                spec = str(transform)
                if not spec or len(spec) > 96 or not TRANSFORM_NAME.fullmatch(spec):
                    result.add(f"{item_path}.transform", f"Ungültige Transformation: {spec!r}.")
                    continue
                name, _, arg = spec.partition(":")
                valid = name in ALLOWED_SIMPLE_TRANSFORMS
                if name in {"prefix", "suffix"}:
                    valid = bool(arg) and len(arg) <= 64
                elif name == "truncate":
                    valid = arg.isdigit() and 1 <= int(arg) <= 256
                elif name in {"scale", "round"}:
                    try:
                        number = float(arg)
                        valid = name == "scale" or (number.is_integer() and 0 <= int(number) <= 6)
                    except (TypeError, ValueError):
                        valid = False
                elif name == "clamp":
                    try:
                        low, high = arg.split(":", 1)
                        valid = float(low) <= float(high)
                    except (ValueError, TypeError):
                        valid = False
                if not valid:
                    result.add(f"{item_path}.transform", f"Nicht unterstützte oder ungültige Transformation: {spec}.")
                    continue
                transforms.append(spec)
            if transforms and kind not in {"title", "text", "entity_value", "row", "list"}:
                result.add(f"{item_path}.transform", "Transformationen sind nur für deklarative Text-/Listenwerte erlaubt.")

            item_template = str(element.get("item_template", ""))
            raw_item_fields = _mapping(element.get("item_fields"))
            item_fields: list[tuple[str, str]] = []
            for alias, raw_field in raw_item_fields.items():
                alias = str(alias)
                field_name = str(raw_field)
                if not TEMPLATE_ALIAS.fullmatch(alias):
                    result.add(f"{item_path}.item_fields.{alias}", "Listen-Alias muss ein einfacher Bezeichner sein.")
                    continue
                if not ITEM_FIELD.fullmatch(field_name):
                    result.add(f"{item_path}.item_fields.{alias}", "Listenfelder dürfen nur sichere Objekt-/Listenpfade wie driver.code oder tyres[0].compound verwenden.")
                    continue
                item_fields.append((alias, field_name))
            try:
                max_items = int(element.get("max_items", 5) or 5)
            except (TypeError, ValueError):
                max_items = 5
                result.add(f"{item_path}.max_items", "max_items muss eine Zahl zwischen 1 und 10 sein.")
            if not 1 <= max_items <= 10:
                result.add(f"{item_path}.max_items", "max_items muss zwischen 1 und 10 liegen.")
                max_items = max(1, min(10, max_items))
            item_separator = str(element.get("item_separator", " · "))
            if len(item_separator) > 16:
                result.add(f"{item_path}.item_separator", "item_separator darf höchstens 16 Zeichen lang sein.")
                item_separator = item_separator[:16]
            if kind == "list":
                if not source:
                    result.add(f"{item_path}.source", "list benötigt eine normale source auf eine Liste/Array.")
                if item_template:
                    scrubbed = TEMPLATE_TOKEN.sub("", item_template)
                    if "{" in scrubbed or "}" in scrubbed:
                        result.add(f"{item_path}.item_template", "item_template erlaubt nur einfache {alias}-Platzhalter.")
                    tokens = set(TEMPLATE_TOKEN.findall(item_template))
                    aliases = {alias for alias, _ in item_fields}
                    for token in sorted(tokens - aliases):
                        result.add(f"{item_path}.item_template", f"Listen-Platzhalter {{{token}}} hat kein item_field.")
                elif raw_item_fields:
                    result.add(f"{item_path}.item_fields", "item_fields benötigen item_template.")
            elif item_template or raw_item_fields or "max_items" in element or "item_separator" in element:
                result.add(f"{item_path}.item_template", "Listenoptionen sind nur für type = list erlaubt.")

            template = str(element.get("template", ""))
            asset = str(element.get("asset", "")).strip()
            fallback_asset = str(element.get("fallback_asset", "")).strip()
            raw_sources = _mapping(element.get("sources"))
            source_bindings: list[tuple[str, str, str, str, tuple[tuple[str, str], ...]]] = []
            for alias, raw_binding in raw_sources.items():
                alias = str(alias)
                if not TEMPLATE_ALIAS.match(alias):
                    result.add(f"{item_path}.sources.{alias}", "Source-Alias muss mit einem Buchstaben beginnen und nur Buchstaben, Zahlen oder _ enthalten.")
                    continue
                binding_map: list[tuple[str, str]] = []
                if isinstance(raw_binding, str):
                    binding_source = raw_binding
                    binding_format = ""
                    binding_fallback = str(element.get("fallback", "–"))
                else:
                    binding = _mapping(raw_binding)
                    binding_source = str(binding.get("source", ""))
                    binding_format = str(binding.get("format", "")).strip()
                    binding_fallback = str(binding.get("fallback", element.get("fallback", "–")))
                    raw_binding_map = binding.get("map")
                    if raw_binding_map is not None:
                        if not isinstance(raw_binding_map, dict):
                            result.add(f"{item_path}.sources.{alias}.map", "map muss eine statische TOML-Lookup-Tabelle sein.")
                        else:
                            if len(raw_binding_map) > 256:
                                result.add(f"{item_path}.sources.{alias}.map", "map darf höchstens 256 Einträge enthalten.")
                            for raw_key, raw_value in list(raw_binding_map.items())[:256]:
                                key = str(raw_key)
                                if not key or len(key) > 128:
                                    result.add(f"{item_path}.sources.{alias}.map", "map-Keys müssen 1–128 Zeichen lang sein.")
                                    continue
                                if isinstance(raw_value, (dict, list, tuple)) or raw_value is None:
                                    result.add(f"{item_path}.sources.{alias}.map.{key}", "map-Werte müssen statische Skalare sein.")
                                    continue
                                value = str(raw_value)
                                if len(value) > 512:
                                    result.add(f"{item_path}.sources.{alias}.map.{key}", "map-Werte dürfen höchstens 512 Zeichen lang sein.")
                                    continue
                                binding_map.append((key, value))
                if not (binding_source.startswith("config.") or binding_source.startswith("entity.") or binding_source.startswith("literal.")):
                    result.add(f"{item_path}.sources.{alias}", "Template-Quelle muss config.*, entity.* oder literal.* sein.")
                if binding_format and not (binding_format in ALLOWED_FORMATS or binding_format.startswith("number:")):
                    result.add(f"{item_path}.sources.{alias}.format", "Nicht unterstütztes Format.")
                source_bindings.append((alias, binding_source, binding_format, binding_fallback, tuple(binding_map)))

            if template:
                if source:
                    result.add(f"{item_path}.source", "Bei template darf source nicht zusätzlich gesetzt sein.")
                if raw_map is not None:
                    result.add(f"{item_path}.map", "map kann nicht zusammen mit template verwendet werden.")
                # Only simple {alias} placeholders are allowed; this prevents
                # expression/attribute syntax from becoming a hidden template language.
                scrubbed = TEMPLATE_TOKEN.sub("", template)
                if "{" in scrubbed or "}" in scrubbed:
                    result.add(f"{item_path}.template", "Template erlaubt ausschließlich einfache Platzhalter wie {name}.")
                tokens = set(TEMPLATE_TOKEN.findall(template))
                aliases = {alias for alias, *_ in source_bindings}
                for token in sorted(tokens - aliases):
                    result.add(f"{item_path}.template", f"Template-Platzhalter {{{token}}} hat keine Source.")
                for alias in sorted(aliases - tokens):
                    result.add(f"{item_path}.sources.{alias}", "Source wird im Template nicht verwendet.", "warning")
            elif raw_sources and not (kind == "image" and asset):
                result.add(f"{item_path}.sources", "sources dürfen nur zusammen mit template oder einem dynamischen image.asset verwendet werden.")

            if kind == "image":
                if not asset:
                    result.add(f"{item_path}.asset", "image benötigt ein lokales asset unter assets/.")
                elif not _asset_template_valid(asset):
                    result.add(f"{item_path}.asset", "asset muss auf eine lokale SVG/PNG-Datei unter assets/ zeigen; erlaubt sind nur einfache {alias}-Platzhalter.")
                else:
                    asset_tokens = set(TEMPLATE_TOKEN.findall(asset))
                    aliases = {alias for alias, *_ in source_bindings}
                    for token in sorted(asset_tokens - aliases):
                        result.add(f"{item_path}.asset", f"Asset-Platzhalter {{{token}}} hat keine Source.")
                    if not asset_tokens and not _asset_static_exists(path, asset, remote_targets):
                        result.add(f"{item_path}.asset", "Statisches Asset existiert nicht im Modulbundle.")
                if fallback_asset:
                    if not _asset_template_valid(fallback_asset) or TEMPLATE_TOKEN.search(fallback_asset):
                        result.add(f"{item_path}.fallback_asset", "fallback_asset muss eine statische lokale SVG/PNG-Datei unter assets/ sein.")
                    elif not _asset_static_exists(path, fallback_asset, remote_targets):
                        result.add(f"{item_path}.fallback_asset", "Fallback-Asset existiert nicht im Modulbundle.")
            elif asset or fallback_asset:
                result.add(f"{item_path}.asset", "asset/fallback_asset sind nur für type = image erlaubt.")

            align = str(element.get("align", "left")).strip().lower() or "left"
            direction = str(element.get("direction", "vertical")).strip().lower() or "vertical"
            justify = str(element.get("justify", "start")).strip().lower() or "start"
            role = str(element.get("role", "")).strip().lower()
            fmt = str(element.get("format", "")).strip()

            if align not in ALLOWED_ALIGNMENTS:
                result.add(f"{item_path}.align", "align muss left, center, right oder stretch sein.")
                align = "left"
            if kind not in {"container", "group"} and align == "stretch":
                result.add(f"{item_path}.align", "stretch ist nur für container/group erlaubt.")
                align = "left"
            if direction not in ALLOWED_DIRECTIONS:
                result.add(f"{item_path}.direction", "direction muss vertical oder horizontal sein.")
                direction = "vertical"
            if justify not in ALLOWED_JUSTIFY:
                result.add(f"{item_path}.justify", "justify muss start, center, end oder space_between sein.")
                justify = "start"
            if role not in ALLOWED_ROLES:
                result.add(f"{item_path}.role", "Unbekannte Textrolle.")
                role = ""
            if fmt and not (fmt in ALLOWED_FORMATS or fmt.startswith("number:")):
                result.add(f"{item_path}.format", "Nicht unterstütztes Format.")

            raw_gap = element.get("gap", 8)
            try:
                gap = max(0, min(64, int(raw_gap)))
            except (TypeError, ValueError):
                result.add(f"{item_path}.gap", "gap muss eine Zahl zwischen 0 und 64 sein.")
                gap = 8

            width = str(element.get("width", "auto")).strip().lower() or "auto"
            height = str(element.get("height", "auto")).strip().lower() or "auto"
            dimension = re.compile(r"^(?:auto|fill|\d+(?:\.\d+)?fr|\d{1,3}%|\d{1,3})$")
            if not dimension.match(width):
                result.add(f"{item_path}.width", "width muss auto, fill, Nfr, N% oder eine Zahl sein.")
                width = "auto"
            if not dimension.match(height):
                result.add(f"{item_path}.height", "height muss auto, fill, Nfr, N% oder eine Zahl sein.")
                height = "auto"

            max_width = str(element.get("max_width", "auto")).strip().lower() or "auto"
            max_height = str(element.get("max_height", "auto")).strip().lower() or "auto"
            max_dimension = re.compile(r"^(?:auto|\d{1,3}%|\d{1,4})$")
            if not max_dimension.match(max_width):
                result.add(f"{item_path}.max_width", "max_width muss auto, N% oder eine Pixelzahl sein.")
                max_width = "auto"
            if not max_dimension.match(max_height):
                result.add(f"{item_path}.max_height", "max_height muss auto, N% oder eine Pixelzahl sein.")
                max_height = "auto"
            fit = str(element.get("fit", "contain")).strip().lower() or "contain"
            if fit not in ALLOWED_IMAGE_FITS:
                result.add(f"{item_path}.fit", "fit muss contain oder cover sein.")
                fit = "contain"
            if kind != "image" and (max_width != "auto" or max_height != "auto" or "fit" in element):
                result.add(f"{item_path}.fit", "max_width/max_height/fit sind nur für type = image erlaubt.")

            children = parse_elements(_list(element.get("children")), f"{item_path}.children", depth + 1)
            if kind in {"container", "group"} and not children:
                result.add(f"{item_path}.children", "Container benötigen mindestens ein Kind.")
            if kind not in {"container", "group"} and children:
                result.add(f"{item_path}.children", "Nur container/group dürfen children enthalten.")

            elements.append(LayoutElement(
                type=kind,
                text=str(element.get("text", "")),
                source=source,
                label=str(element.get("label", "")),
                size=max(12, min(96, int(element.get("size", 22) or 22))),
                bold=bool(element.get("bold", False)),
                max_lines=max(1, min(8, int(element.get("max_lines", 1) or 1))),
                when=str(element.get("when", "")),
                format=fmt,
                fallback=str(element.get("fallback", "–")),
                value_map=tuple(value_map),
                transforms=tuple(transforms),
                template=template,
                sources=tuple(source_bindings),
                role=role,
                align=align,
                direction=direction,
                justify=justify,
                gap=gap,
                width=width,
                height=height,
                children=tuple(children),
                asset=asset,
                fallback_asset=fallback_asset,
                max_width=max_width,
                max_height=max_height,
                fit=fit,
                max_items=max_items,
                item_template=item_template,
                item_fields=tuple(item_fields),
                item_separator=item_separator,
            ))
        return elements

    elements = parse_elements(_list(_mapping(data.get("layout")).get("elements")), "layout.elements")
    overview_elements: list[LayoutElement] = []
    curnt_elements: list[LayoutElement] = []
    visibility = ("morning", "day", "evening")
    relevance_when = ""
    relevance_overview_when = ""
    relevance_curnt_when = ""
    relevance_any: tuple[RelevanceRule, ...] = ()
    relevance_overview_any: tuple[RelevanceRule, ...] = ()
    relevance_curnt_any: tuple[RelevanceRule, ...] = ()
    relevance_notification_any: tuple[RelevanceRule, ...] = ()
    if api_version == 2:
        layouts = _mapping(data.get("layouts"))
        overview_elements = parse_elements(_list(_mapping(layouts.get("overview")).get("elements")), "layouts.overview.elements")
        curnt_elements = parse_elements(_list(_mapping(layouts.get("curnt")).get("elements")), "layouts.curnt.elements")
        if not overview_elements and not curnt_elements and not _mapping(data.get("notification")):
            result.add("layouts", "API 2 benötigt mindestens einen Ausgabekanal: Overview-Layout, CURNT-Mode-Layout oder [notification].")
        # API-2 Overview membership is user-owned DisplayConfig, exactly like
        # standard modules. Older bundles may contain presentation.visibility;
        # keep accepting the field for compatibility, but never let it narrow
        # the three configurable Overview containers.
        visibility = ("morning", "day", "evening")
        relevance = _mapping(data.get("relevance"))
        relevance_when = str(relevance.get("when", ""))
        # API-2 may refine relevance per presentation design.  `when` remains
        # the backwards-compatible fallback for both designs.
        relevance_overview_when = str(relevance.get("overview", ""))
        relevance_curnt_when = str(relevance.get("curnt", ""))

        def parse_relevance_rules(key: str) -> tuple[RelevanceRule, ...]:
            raw_rules = _list(relevance.get(key))
            if len(raw_rules) > 16:
                result.add(f"relevance.{key}", "Höchstens 16 Vergleichsregeln sind erlaubt.")
            parsed: list[RelevanceRule] = []
            for index, raw_rule in enumerate(raw_rules[:16]):
                rule = _mapping(raw_rule)
                prefix = f"relevance.{key}[{index}]"
                source = str(rule.get("source", "")).strip()
                operator = str(rule.get("operator", "eq")).strip().lower() or "eq"
                value = rule.get("value", "")
                label_source = str(rule.get("label_source", "")).strip()
                if not (source.startswith("config.") or source.startswith("entity.") or source.startswith("literal.")):
                    result.add(f"{prefix}.source", "Quelle muss config.*, entity.* oder literal.* sein.")
                    continue
                if operator not in ALLOWED_RELEVANCE_OPERATORS:
                    result.add(f"{prefix}.operator", "Erlaubt sind eq, ne, gt, gte, lt oder lte.")
                    continue
                if isinstance(value, (dict, list)):
                    result.add(f"{prefix}.value", "Vergleichswert muss ein statischer skalarer Wert sein.")
                    continue
                if label_source and not (label_source.startswith("config.") or label_source.startswith("entity.") or label_source.startswith("literal.")):
                    result.add(f"{prefix}.label_source", "Label-Quelle muss config.*, entity.* oder literal.* sein.")
                    continue
                parsed.append(RelevanceRule(source=source, operator=operator, value=value, label_source=label_source))
            return tuple(parsed)

        relevance_any = parse_relevance_rules("any")
        relevance_overview_any = parse_relevance_rules("overview_any")
        relevance_curnt_any = parse_relevance_rules("curnt_any")
        relevance_notification_any = parse_relevance_rules("notification_any")
    elif not elements:
        result.add("layout.elements", "Mindestens ein Layoutbaustein ist erforderlich.")

    live_capable = False
    live_rule = None
    live_default_enabled = False
    live = _mapping(data.get("live"))
    if live:
        if api_version < 2:
            result.add("live", "Der generische LIVE-Vertrag benötigt API 2.")
        live_capable = bool(live.get("capable", False))
        live_default_enabled = bool(live.get("default_enabled", False)) if live_capable else False
        source = str(live.get("source", "")).strip()
        operator = str(live.get("operator", "eq")).strip().lower() or "eq"
        value = live.get("value", "")
        if live_capable:
            if not (source.startswith("config.") or source.startswith("entity.") or source.startswith("literal.")):
                result.add("live.source", "LIVE-Quelle muss config.*, entity.* oder literal.* sein.")
            elif operator not in ALLOWED_RELEVANCE_OPERATORS:
                result.add("live.operator", "Erlaubt sind eq, ne, gt, gte, lt oder lte.")
            elif isinstance(value, (dict, list)):
                result.add("live.value", "LIVE-Vergleichswert muss skalar sein.")
            else:
                live_rule = RelevanceRule(source=source, operator=operator, value=value)

    refresh_on_event: tuple[str, ...] = ()
    refresh_every_minutes: int | None = None
    refresh = _mapping(data.get("refresh"))
    if refresh:
        if api_version < 2:
            result.add("refresh", "Der generische Refresh-Vertrag benötigt API 2.")
        raw_on_event = refresh.get("on_event", [])
        if not isinstance(raw_on_event, list):
            result.add("refresh.on_event", "Muss eine Liste von config.fields-Schlüsseln sein.")
        else:
            values: list[str] = []
            for index, raw_key in enumerate(raw_on_event):
                key = str(raw_key).strip()
                if not key or key not in seen_fields:
                    result.add(f"refresh.on_event[{index}]", "Muss einen vorhandenen config.fields-Schlüssel referenzieren.")
                    continue
                if key not in values:
                    values.append(key)
            refresh_on_event = tuple(values)
        if "every_minutes" in refresh:
            try:
                cadence = int(refresh.get("every_minutes"))
                if not 1 <= cadence <= 60:
                    raise ValueError
                refresh_every_minutes = cadence
            except (TypeError, ValueError):
                result.add("refresh.every_minutes", "Muss eine ganze Zahl zwischen 1 und 60 sein.")

    presentation = _mapping(data.get("presentation"))
    auto_foreground_default = False
    default_conditions: tuple[tuple[str, str, str, Any], ...] = ()
    default_condition_logic = "and"
    if presentation:
        if "focus_while" in presentation:
            result.add(
                "presentation.focus_while",
                "focus_while wurde entfernt. Verwende normale Anzeige-Bedingungen und presentation.auto_foreground.",
            )
        raw_auto_foreground = presentation.get("auto_foreground", False)
        if not isinstance(raw_auto_foreground, bool):
            result.add("presentation.auto_foreground", "Muss true oder false sein.")
        else:
            auto_foreground_default = raw_auto_foreground
        raw_defaults = presentation.get("default_conditions", [])
        if raw_defaults:
            if not isinstance(raw_defaults, list):
                result.add("presentation.default_conditions", "Muss eine Liste von Condition-Defaults sein.")
            else:
                parsed_defaults: list[tuple[str, str, str, Any]] = []
                for index, raw in enumerate(raw_defaults[:10]):
                    item = _mapping(raw)
                    field = str(item.get("field", "")).strip()
                    attribute = str(item.get("attribute", "state")).strip() or "state"
                    operator = str(item.get("operator", "eq")).strip().lower() or "eq"
                    value = item.get("value", "")
                    if field not in seen_fields:
                        result.add(f"presentation.default_conditions[{index}].field", "Muss einen vorhandenen config.fields-Schlüssel referenzieren.")
                        continue
                    if operator not in {"eq", "ne", "gt", "gte", "lt", "lte", "contains"}:
                        result.add(f"presentation.default_conditions[{index}].operator", "Nicht unterstützter Condition-Operator.")
                        continue
                    if isinstance(value, (dict, list)):
                        result.add(f"presentation.default_conditions[{index}].value", "Condition-Wert muss skalar sein.")
                        continue
                    parsed_defaults.append((field, attribute, operator, value))
                default_conditions = tuple(parsed_defaults)
        default_condition_logic = str(presentation.get("default_condition_logic", "and")).strip().lower() or "and"
        if default_condition_logic not in {"and", "or"}:
            result.add("presentation.default_condition_logic", "Muss and oder or sein.")
            default_condition_logic = "and"

    notification = None
    raw_notification = _mapping(data.get("notification"))
    if raw_notification:
        if api_version < 2:
            result.add("notification", "Der gemeinsame Notification-Vertrag benötigt API 2.")
        notification_kind = str(raw_notification.get("kind", "message")).strip().lower() or "message"
        if notification_kind not in ALLOWED_NOTIFICATION_KINDS:
            result.add("notification.kind", "Erlaubt sind warning, message oder info.")
        source_label = " ".join(str(raw_notification.get("source", "")).split()).strip()
        if not source_label or len(source_label) > 40:
            result.add("notification.source", "Quelle/Absender fehlt oder ist länger als 40 Zeichen.")
        notification_text = " ".join(str(raw_notification.get("text", "")).split()).strip()
        text_source = str(raw_notification.get("text_source", "")).strip()
        template = str(raw_notification.get("template", "")).strip()
        fallback = " ".join(str(raw_notification.get("fallback", "")).split()).strip()
        match_template = str(raw_notification.get("match_template", "")).strip()
        match_separator = str(raw_notification.get("match_separator", ", "))
        match_last_separator = str(raw_notification.get("match_last_separator", " und "))
        if notification_text and (text_source or template or match_template):
            result.add("notification", "text darf nicht gleichzeitig mit text_source oder template gesetzt werden.")
        if sum(bool(x) for x in (text_source, template, match_template)) > 1:
            result.add("notification", "text_source, template und match_template schließen sich gegenseitig aus.")
        if not (notification_text or text_source or template or match_template):
            result.add("notification", "Notification benötigt text, text_source, template oder match_template.")
        if match_template:
            if "{matches}" not in match_template:
                result.add("notification.match_template", "match_template benötigt den Platzhalter {matches}.")
            if len(match_template) > 180:
                result.add("notification.match_template", "match_template darf höchstens 180 Zeichen lang sein.")
            if len(match_separator) > 12 or len(match_last_separator) > 12:
                result.add("notification.match_separator", "Trenntexte dürfen höchstens 12 Zeichen lang sein.")
        if notification_text and len(notification_text) > 180:
            result.add("notification.text", "Notification-Text darf höchstens 180 Zeichen lang sein.")
        if text_source and not (text_source.startswith("config.") or text_source.startswith("entity.") or text_source.startswith("literal.")):
            result.add("notification.text_source", "Quelle muss config.*, entity.* oder literal.* sein.")
        source_bindings: list[tuple[str, str, str, str, tuple[tuple[str, str], ...]]] = []
        raw_sources = raw_notification.get("sources", {})
        if raw_sources and not isinstance(raw_sources, dict):
            result.add("notification.sources", "sources muss eine statische TOML-Tabelle sein.")
            raw_sources = {}
        if isinstance(raw_sources, dict):
            if len(raw_sources) > 12:
                result.add("notification.sources", "Eine Notification darf höchstens 12 Template-Sources verwenden.")
            for alias, raw_binding in list(raw_sources.items())[:12]:
                alias = str(alias)
                if not TEMPLATE_ALIAS.fullmatch(alias):
                    result.add(f"notification.sources.{alias}", "Ungültiger Template-Alias.")
                    continue
                binding_map: list[tuple[str, str]] = []
                if isinstance(raw_binding, dict):
                    binding = _mapping(raw_binding)
                    source = str(binding.get("source", "")).strip()
                    fmt = str(binding.get("format", "")).strip()
                    source_fallback = str(binding.get("fallback", fallback))
                    raw_binding_map = binding.get("map")
                    if raw_binding_map is not None:
                        if not isinstance(raw_binding_map, dict):
                            result.add(f"notification.sources.{alias}.map", "map muss eine statische TOML-Lookup-Tabelle sein.")
                        else:
                            if len(raw_binding_map) > 256:
                                result.add(f"notification.sources.{alias}.map", "map darf höchstens 256 Einträge enthalten.")
                            for raw_key, raw_value in list(raw_binding_map.items())[:256]:
                                key = str(raw_key)
                                if not key or len(key) > 128:
                                    result.add(f"notification.sources.{alias}.map", "map-Keys müssen 1–128 Zeichen lang sein.")
                                    continue
                                if isinstance(raw_value, (dict, list, tuple)) or raw_value is None:
                                    result.add(f"notification.sources.{alias}.map.{key}", "map-Werte müssen statische Skalare sein.")
                                    continue
                                value = str(raw_value)
                                if len(value) > 512:
                                    result.add(f"notification.sources.{alias}.map.{key}", "map-Werte dürfen höchstens 512 Zeichen lang sein.")
                                    continue
                                binding_map.append((key, value))
                else:
                    source = str(raw_binding).strip()
                    fmt = ""
                    source_fallback = fallback
                if not (source.startswith("config.") or source.startswith("entity.") or source.startswith("literal.")):
                    result.add(f"notification.sources.{alias}", "Quelle muss config.*, entity.* oder literal.* sein.")
                    continue
                if fmt and not (fmt in ALLOWED_FORMATS or re.fullmatch(r"number:[0-4]", fmt)):
                    result.add(f"notification.sources.{alias}.format", "Nicht unterstütztes Format.")
                    continue
                source_bindings.append((alias, source, fmt, source_fallback, tuple(binding_map)))
        if template:
            tokens = TEMPLATE_TOKEN.findall(template)
            if not tokens:
                result.add("notification.template", "Template benötigt mindestens einen {alias}-Platzhalter.")
            undefined = sorted(set(tokens) - {alias for alias, *_ in source_bindings})
            if undefined:
                result.add("notification.template", "Nicht definierte Template-Sources: " + ", ".join(undefined))
            if len(template) > 180:
                result.add("notification.template", "Notification-Template darf höchstens 180 Zeichen lang sein.")
        elif source_bindings:
            result.add("notification.sources", "sources sind nur zusammen mit template zulässig.")
        notification = ModuleNotification(
            kind=notification_kind, source_label=source_label, text=notification_text,
            text_source=text_source, template=template, sources=tuple(source_bindings), fallback=fallback,
            match_template=match_template, match_separator=match_separator, match_last_separator=match_last_separator,
        )

    led = _mapping(data.get("led"))
    led_effect = str(led.get("effect", "")).strip()
    led_required = bool(led.get("required", False))
    if led_effect not in ALLOWED_LED_EFFECTS:
        result.add("led.effect", "Nicht unterstützter LED-Effekt. Erlaubt sind nur die dokumentierten CURNT-Effekte.")
    led_state = None
    raw_led_state = _mapping(led.get("state"))
    if raw_led_state:
        state_source = str(raw_led_state.get("source", "")).strip()
        if not (state_source.startswith("config.") or state_source.startswith("entity.") or state_source.startswith("literal.")):
            result.add("led.state.source", "LED-State-Quelle muss config.*, entity.* oder literal.* sein.")
        raw_effect_map = raw_led_state.get("map", {})
        effect_map: list[tuple[str, str]] = []
        if not isinstance(raw_effect_map, dict):
            result.add("led.state.map", "LED-State-map muss eine statische TOML-Lookup-Tabelle sein.")
        else:
            if len(raw_effect_map) > 32:
                result.add("led.state.map", "LED-State-map darf höchstens 32 Einträge enthalten.")
            for key, effect in list(raw_effect_map.items())[:32]:
                effect = str(effect).strip()
                if effect not in ALLOWED_LED_EFFECTS:
                    result.add(f"led.state.map.{key}", "Nicht unterstützter CURNT-LED-Effekt.")
                    continue
                effect_map.append((str(key), effect))
        fallback_effect = str(raw_led_state.get("fallback", led_effect)).strip()
        if fallback_effect not in ALLOWED_LED_EFFECTS:
            result.add("led.state.fallback", "Nicht unterstützter LED-Fallback-Effekt.")
        if led_effect and fallback_effect != led_effect:
            result.add("led.effect", "Bei led.state ist led.effect nur als identischer Fallback zulässig.", "warning")
        led_state = LedStateRule(source=state_source, effect_map=tuple(effect_map), fallback_effect=fallback_effect)

    # Hue is a separate optional output capability; no bridge credentials or
    # device identifiers may appear in this contract. The master resolves it.
    hue_effect = ""
    hue_state = None
    if "hue" in data:
        raw_hue = data["hue"]
        if api_version != 2 or not isinstance(raw_hue, dict):
            result.add("hue", "Hue requires a declarative API-2 table.")
        else:
            allowed_hue = {"", "solid_red", "solid_yellow", "solid_green", "solid_blue", "solid_white"}
            if set(raw_hue) - {"effect", "state"}:
                result.add("hue", "Only effect and state are allowed.")
            hue_effect = str(raw_hue.get("effect", "")).strip()
            if hue_effect not in allowed_hue:
                result.add("hue.effect", "Unsupported Hue effect.")
            if "state" in raw_hue:
                rule = raw_hue["state"]
                if not isinstance(rule, dict) or set(rule) - {"source", "map", "fallback"}:
                    result.add("hue.state", "Invalid declarative Hue state rule.")
                else:
                    source = str(rule.get("source", "")).strip()
                    mapping = rule.get("map", {})
                    fallback = str(rule.get("fallback", hue_effect)).strip()
                    if not source.startswith(("config.", "entity.", "literal.")) or not source.partition(".")[2]:
                        result.add("hue.state.source", "Use config.*, entity.* or literal.*.")
                    if not isinstance(mapping, dict) or not 1 <= len(mapping) <= 32 or any(not isinstance(v,str) or v not in allowed_hue for v in mapping.values()):
                        result.add("hue.state.map", "Use up to 32 known solid Hue effects (empty releases output).")
                    elif fallback not in allowed_hue:
                        result.add("hue.state.fallback", "Unsupported Hue effect.")
                    else:
                        hue_state = LedStateRule(source=source, effect_map=tuple((str(k),v) for k,v in mapping.items()), fallback_effect=fallback)
            if not hue_effect and hue_state is None:
                result.add("hue", "Declare an effect or a state rule.")

    if api_version == 1:
        result.add("module.api_version", "API 1 ist Legacy. Bestehende Module bleiben kompatibel; neue Module sollen API 2 verwenden.", "warning")

    if result.valid:
        result.manifest = DeclarativeModuleManifest(
            path=path, id=module_id, name=name, description=description,
            version=version, api_version=api_version, stage=stage,
            author=str(module.get("author", "")), license=str(module.get("license", "")),
            default_visibility_seconds=max(30, int(module.get("default_visibility_seconds", 180) or 180)),
            config_fields=tuple(config_fields), layout=tuple(elements),
            overview_layout=tuple(overview_elements), curnt_layout=tuple(curnt_elements),
            visibility=visibility, relevance_when=relevance_when,
            relevance_overview_when=relevance_overview_when, relevance_curnt_when=relevance_curnt_when,
            relevance_any=relevance_any, relevance_overview_any=relevance_overview_any, relevance_curnt_any=relevance_curnt_any, relevance_notification_any=relevance_notification_any,
            live_capable=live_capable, live_rule=live_rule, live_default_enabled=live_default_enabled,
            refresh_on_event=refresh_on_event, refresh_every_minutes=refresh_every_minutes,
            auto_foreground_default=auto_foreground_default,
            default_conditions=default_conditions, default_condition_logic=default_condition_logic,
            led_effect=led_effect, led_required=led_required, led_state=led_state,
            notification=notification, remote_assets=tuple(remote_assets), preview_entities=tuple(preview_entities),
            preview_config=tuple(preview_config), compatibility_min_curnt=compatibility_min_curnt,
            hue_effect=hue_effect, hue_state=hue_state,
        )
    return result


def validate_module_text_bundle(text: str) -> ModuleValidationResult:
    result = ModuleValidationResult()
    try:
        files = parse_text_bundle(text)
    except ValueError as error:
        result.add("bundle", str(error))
        return result
    with tempfile.TemporaryDirectory(prefix="curnt-module-") as temporary:
        root = Path(temporary)
        for name, content in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        return validate_module_directory(root)
