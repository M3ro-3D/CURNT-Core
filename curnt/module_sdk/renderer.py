from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
from typing import Mapping

from PIL import Image
from zoneinfo import ZoneInfo

from curnt.models import EntityState, OverviewNotification
from curnt.module_outputs import custom_output_capabilities, output_enabled
from curnt.modules.base import ModuleCondition
from curnt.condition_engine import evaluate_conditions
from curnt.render.canvas import Canvas, CONTENT_BOTTOM, MARGIN, WIDTH
from .models import DeclarativeModuleManifest, LayoutElement
from .config_store import effective_module_config


_ROLE_SIZES = {
    "hero": 64,
    "title": 36,
    "heading": 26,
    "body": 22,
    "small": 16,
    "caption": 14,
}


def _entity_for(key: str, config: Mapping[str, object], states: Mapping[str, EntityState]):
    return states.get(str(config.get(key, "")))


_NESTED_PATH_TOKEN = re.compile(r"(?:^|\.)([A-Za-z_][A-Za-z0-9_-]*)|\[(\d{1,4})\]")


def _nested_path_tokens(path: str) -> list[str | int] | None:
    """Parse a bounded declarative object/list path without expressions.

    Supported examples: ``positions[0].driver.code`` and ``driver.givenName``.
    Quoted keys, slices, wildcards, calls and negative indices are deliberately
    not part of the module contract.
    """
    raw = str(path or "").strip()
    if not raw or len(raw) > 512:
        return None
    tokens: list[str | int] = []
    pos = 0
    for match in _NESTED_PATH_TOKEN.finditer(raw):
        if match.start() != pos:
            return None
        if match.group(1) is not None:
            tokens.append(match.group(1))
        else:
            tokens.append(int(match.group(2)))
        pos = match.end()
        if len(tokens) > 32:
            return None
    return tokens if pos == len(raw) and tokens else None


def _resolve_nested_value(value, path: str, fallback=None):
    tokens = _nested_path_tokens(path)
    if tokens is None:
        return fallback
    current = value
    for token in tokens:
        if isinstance(token, int):
            if not isinstance(current, (list, tuple)) or token >= len(current):
                return fallback
            current = current[token]
        else:
            if not isinstance(current, Mapping) or token not in current:
                return fallback
            current = current[token]
        if current is None:
            return fallback
    return current if current != "" else fallback


def _resolve_raw(source: str, config: Mapping[str, object], states: Mapping[str, EntityState], fallback=None):
    if source.startswith("literal."):
        return source[8:]
    if source.startswith("config."):
        value = config.get(source[7:], None)
        return value if value not in (None, "") else fallback
    if source.startswith("entity."):
        parts = source.split(".")
        if len(parts) < 2:
            return fallback
        entity = _entity_for(parts[1], config, states)
        if not entity or str(entity.state).lower() in {"unknown", "unavailable", "none", ""}:
            return fallback
        if len(parts) >= 4 and parts[2] in {"attribute", "attributes"}:
            attribute_path = ".".join(parts[3:])
            # Preserve the historical exact HA attribute lookup first. This
            # keeps unusual attribute names containing dots compatible. Only
            # when no exact key exists do we interpret the tail as a nested
            # object/list path.
            if attribute_path in entity.attributes:
                value = entity.attributes.get(attribute_path)
            else:
                value = _resolve_nested_value(entity.attributes, attribute_path, fallback)
            return value if value not in (None, "") else fallback
        return entity.state
    return fallback if source else ""


def _resolve(source: str, config: Mapping[str, object], states: Mapping[str, EntityState], fallback: str = "–") -> str:
    value = _resolve_raw(source, config, states, fallback)
    return str(value) if value not in (None, "") else fallback

def _truthy(expression: str, config: Mapping[str, object], states: Mapping[str, EntityState]) -> bool:
    expression = str(expression or "").strip()
    if not expression:
        return True
    negate = expression.startswith("!")
    if negate:
        expression = expression[1:].strip()
    value = _resolve(expression, config, states, "")
    truth = str(value).strip().casefold() not in {"", "0", "false", "off", "none", "unknown", "unavailable", "–"}
    return not truth if negate else truth


def _parse_datetime(value: str, timezone_name: str) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is not None:
            try:
                dt = dt.astimezone(ZoneInfo(str(timezone_name or "Europe/Berlin")))
            except Exception:
                pass
        return dt
    except (TypeError, ValueError):
        return None


def _format(value: str, spec: str, *, timezone_name: str = "Europe/Berlin", language: str = "de") -> str:
    if not spec:
        return value
    try:
        if spec.startswith("number:"):
            decimals = max(0, min(4, int(spec.split(":", 1)[1])))
            return f"{float(value):.{decimals}f}"
        if spec == "percent":
            return f"{float(value):g} %"
        if spec == "temperature":
            return f"{float(value):g}°"
        if spec in {"datetime_short", "date_short", "time_short"}:
            dt = _parse_datetime(value, timezone_name)
            if dt is None:
                return value
            if str(language).lower().startswith("de"):
                weekdays = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
            else:
                weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
            if spec == "datetime_short":
                return f"{weekdays[dt.weekday()]} {dt:%d.%m. %H:%M}"
            if spec == "date_short":
                return f"{weekdays[dt.weekday()]} {dt:%d.%m.}"
            return f"{dt:%H:%M}"
    except (TypeError, ValueError):
        return value
    return value


_TEMPLATE_TOKEN = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")


_SAFE_ASSET_SEGMENT = re.compile(r"^[A-Za-z0-9._-]+$")


def _asset_path(element: LayoutElement, root: Path, config: Mapping[str, object],
                states: Mapping[str, EntityState]) -> Path | None:
    template = str(element.asset or "").strip()
    if not template:
        return None
    values: dict[str, str] = {}
    for alias, source, _spec, fallback, _value_map in element.sources:
        value = _resolve(source, config, states, fallback).strip()
        if not _SAFE_ASSET_SEGMENT.fullmatch(value) or value in {".", ".."}:
            value = ""
        values[alias] = value

    invalid = False
    def replace(match: re.Match[str]) -> str:
        nonlocal invalid
        value = values.get(match.group(1), "")
        if not value:
            invalid = True
        return value

    relative = _TEMPLATE_TOKEN.sub(replace, template)
    candidates = [] if invalid else [relative]
    if element.fallback_asset:
        candidates.append(str(element.fallback_asset))
    assets_root = (root / "assets").resolve()
    for candidate in candidates:
        try:
            target = (root / candidate).resolve()
            if target.is_relative_to(assets_root) and target.is_file() and target.suffix.lower() in {".svg", ".png"}:
                return target
        except (OSError, ValueError):
            continue
    return None


def _asset_rgba(path: Path, *, output_width: int | None = None, output_height: int | None = None) -> Image.Image:
    if path.suffix.lower() == ".svg":
        kwargs: dict[str, object] = {"url": str(path)}
        if output_width and output_height:
            kwargs.update(output_width=max(1, output_width), output_height=max(1, output_height))
        # CairoSVG is optional at web-startup time. Import it only for an SVG
        # render so a thin Satellite can expose System/Diagnose without the
        # native Cairo stack that only SVG rendering requires.
        import cairosvg
        payload = cairosvg.svg2png(**kwargs)
        with Image.open(BytesIO(payload)) as image:
            return image.convert("RGBA")
    with Image.open(path) as image:
        return image.convert("RGBA")


def _max_dimension_pixels(spec: str, total: int) -> int | None:
    value = str(spec or "auto").strip().lower()
    if value == "auto":
        return None
    return _dimension_pixels(value, total)


def _image_box_size(element: LayoutElement, natural: tuple[int, int], available_width: int,
                    height_hint: int | None) -> tuple[int, int]:
    natural_w, natural_h = max(1, natural[0]), max(1, natural[1])
    ratio = natural_w / natural_h
    max_w = _max_dimension_pixels(element.max_width, available_width)
    max_h = _max_dimension_pixels(element.max_height, height_hint or natural_h)
    allowed_w = min(available_width, max_w) if max_w is not None else available_width
    allowed_h = max_h if max_h is not None else (height_hint if height_hint is not None else natural_h)

    width_spec = str(element.width or "auto").lower()
    height_spec = str(element.height or "auto").lower()
    requested_w = available_width if width_spec == "fill" else _dimension_pixels(width_spec, available_width)
    requested_h = (height_hint if height_spec == "fill" else _dimension_pixels(height_spec, height_hint or natural_h))

    if requested_w is None and requested_h is None:
        box_w, box_h = natural_w, natural_h
        scale = min(1.0, allowed_w / box_w if box_w else 1.0, allowed_h / box_h if box_h else 1.0)
        box_w, box_h = max(1, round(box_w * scale)), max(1, round(box_h * scale))
    elif requested_w is not None and requested_h is None:
        box_w = min(max(1, requested_w), max(1, allowed_w))
        box_h = max(1, round(box_w / ratio))
        if box_h > allowed_h:
            box_h = max(1, allowed_h)
            box_w = max(1, round(box_h * ratio))
    elif requested_w is None and requested_h is not None:
        box_h = min(max(1, requested_h), max(1, allowed_h))
        box_w = max(1, round(box_h * ratio))
        if box_w > allowed_w:
            box_w = max(1, allowed_w)
            box_h = max(1, round(box_w / ratio))
    else:
        box_w = min(max(1, requested_w or 1), max(1, allowed_w))
        box_h = min(max(1, requested_h or 1), max(1, allowed_h))
    return box_w, box_h


def _measure_image(element: LayoutElement, root: Path, config, states, width: int, height_hint: int | None) -> int:
    path = _asset_path(element, root, config, states)
    if path is None:
        return 0
    try:
        image = _asset_rgba(path)
    except Exception:
        return 0
    _box_w, box_h = _image_box_size(element, image.size, width, height_hint)
    return box_h


def _render_image(canvas: Canvas, element: LayoutElement, root: Path, config, states,
                  x: int, y: int, width: int, height: int) -> int:
    path = _asset_path(element, root, config, states)
    if path is None:
        return 0
    try:
        source = _asset_rgba(path)
        box_w, box_h = _image_box_size(element, source.size, width, height or None)
        src_w, src_h = source.size
        if element.fit == "cover":
            scale = max(box_w / src_w, box_h / src_h)
        else:
            scale = min(box_w / src_w, box_h / src_h)
        target_w = max(1, round(src_w * scale))
        target_h = max(1, round(src_h * scale))
        # Rasterize SVG at target size so vector outlines stay crisp on e-paper.
        if path.suffix.lower() == ".svg":
            source = _asset_rgba(path, output_width=target_w, output_height=target_h)
        else:
            source = source.resize((target_w, target_h), Image.Resampling.LANCZOS)
        if element.fit == "cover" and (target_w > box_w or target_h > box_h):
            left = max(0, (target_w - box_w) // 2)
            top = max(0, (target_h - box_h) // 2)
            source = source.crop((left, top, left + box_w, top + box_h))
            target_w, target_h = source.size

        if element.align == "center":
            px = x + max(0, (width - target_w) // 2)
        elif element.align == "right":
            px = x + max(0, width - target_w)
        else:
            px = x
        py = y + max(0, (box_h - target_h) // 2)

        if canvas.image.mode == "1":
            # Preserve alpha by compositing onto white, then threshold without
            # dithering. Black vector outlines remain as sharp as 1-bit text.
            white = Image.new("RGBA", source.size, (255, 255, 255, 255))
            white.alpha_composite(source)
            gray = white.convert("L")
            mono = gray.point(lambda value: 0 if value < 192 else 255, mode="1")
            canvas.image.paste(mono, (px, py))
        else:
            canvas.image.paste(source.convert(canvas.image.mode), (px, py), source.getchannel("A"))
        return box_h
    except Exception:
        return 0



def _apply_transforms(value: str, transforms: tuple[str, ...]) -> str:
    result = str(value)
    for spec in transforms:
        name, _, arg = str(spec).partition(":")
        try:
            if name == "strip":
                result = result.strip()
            elif name == "upper":
                result = result.upper()
            elif name == "lower":
                result = result.lower()
            elif name == "prefix":
                result = arg + result
            elif name == "suffix":
                result = result + arg
            elif name == "truncate":
                limit = int(arg)
                result = result if len(result) <= limit else result[:max(1, limit - 1)].rstrip() + "…"
            elif name == "scale":
                result = str(float(result) * float(arg))
            elif name == "round":
                decimals = int(arg)
                result = f"{float(result):.{decimals}f}"
            elif name == "clamp":
                low, high = arg.split(":", 1)
                result = str(max(float(low), min(float(high), float(result))))
        except (TypeError, ValueError, OverflowError):
            continue
    return result


def _list_value(element: LayoutElement, config: Mapping[str, object], states: Mapping[str, EntityState]) -> str:
    raw = _resolve_raw(element.source, config, states, None)
    if not isinstance(raw, (list, tuple)):
        return element.fallback
    lines: list[str] = []
    fields = dict(element.item_fields)
    for item in list(raw)[:element.max_items]:
        if element.item_template:
            if not isinstance(item, Mapping):
                continue
            values = {
                alias: str(_resolve_nested_value(item, field, element.fallback))
                for alias, field in fields.items()
            }
            line = _TEMPLATE_TOKEN.sub(lambda match: values.get(match.group(1), element.fallback), element.item_template)
        else:
            if isinstance(item, Mapping):
                line = element.item_separator.join(str(value) for value in item.values())
            else:
                line = str(item)
        line = _apply_transforms(line, element.transforms)
        if line:
            lines.append(line)
    return "\n".join(lines) if lines else element.fallback


def _compose_template(element: LayoutElement, config: Mapping[str, object],
                      states: Mapping[str, EntityState], *,
                      timezone_name: str, language: str) -> str:
    values: dict[str, str] = {}
    for alias, source, spec, fallback, value_map in element.sources:
        raw = _resolve_raw(source, config, states, None)
        if raw not in (None, "") and value_map:
            raw = dict(value_map).get(str(raw), None)
        if raw in (None, ""):
            values[alias] = fallback
            continue
        formatted = _format(
            str(raw), spec,
            timezone_name=timezone_name,
            language=language,
        )
        values[alias] = formatted if formatted not in (None, "") else fallback

    def replace(match: re.Match[str]) -> str:
        return values.get(match.group(1), element.fallback)

    return _TEMPLATE_TOKEN.sub(replace, element.template)


def _element_value(element: LayoutElement, config: Mapping[str, object],
                   states: Mapping[str, EntityState], *,
                   timezone_name: str, language: str) -> str:
    if element.type == "list":
        value = _list_value(element, config, states)
    elif element.template:
        value = _compose_template(
            element, config, states,
            timezone_name=timezone_name, language=language,
        )
    elif element.source:
        value = _resolve(element.source, config, states, element.fallback)
        if element.value_map:
            lookup = dict(element.value_map)
            value = lookup.get(value, element.fallback)
        value = _apply_transforms(value, element.transforms)
    else:
        value = _apply_transforms(element.text, element.transforms)
    return _format(
        value, element.format,
        timezone_name=timezone_name,
        language=language,
    )


def _compare_relevance_value(actual, operator: str, expected) -> bool:
    if actual in (None, ""):
        return False
    op = str(operator or "eq").lower()
    if op in {"gt", "gte", "lt", "lte"}:
        try:
            left = float(actual)
            right = float(expected)
        except (TypeError, ValueError):
            return False
        return {
            "gt": left > right, "gte": left >= right,
            "lt": left < right, "lte": left <= right,
        }[op]
    left = str(actual).strip()
    right = str(expected).strip()
    return left == right if op == "eq" else left != right


def _relevance_rules_for(manifest: DeclarativeModuleManifest, design: str):
    if manifest.api_version < 2:
        return ()
    design = str(design).lower()
    if design == "notification":
        # Notification gets an independent structured relevance group when a
        # module declares one.  Falling back to Overview preserves the rc35
        # match_template contract for existing bundles.
        notification_rules = tuple(getattr(manifest, "relevance_notification_any", ()))
        if notification_rules:
            return notification_rules
        return tuple(getattr(manifest, "relevance_overview_any", ()) or getattr(manifest, "relevance_any", ()))
    if design == "curnt":
        return tuple(getattr(manifest, "relevance_curnt_any", ()) or getattr(manifest, "relevance_any", ()))
    return tuple(getattr(manifest, "relevance_overview_any", ()) or getattr(manifest, "relevance_any", ()))


def _matching_relevance_rules(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                              states: Mapping[str, EntityState], *, design: str):
    effective = effective_module_config(manifest, config)
    matches = []
    for rule in _relevance_rules_for(manifest, design):
        actual = _resolve_raw(rule.source, effective, states, None)
        if _compare_relevance_value(actual, rule.operator, rule.value):
            matches.append(rule)
    return tuple(matches)

def resolve_module_notification(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                                states: Mapping[str, EntityState], *,
                                timezone_name: str = "Europe/Berlin", language: str = "de") -> OverviewNotification | None:
    """Resolve the shared API-2 compact notification; eligibility remains CURNT-owned."""
    spec = getattr(manifest, "notification", None)
    if spec is None:
        return None
    effective = effective_module_config(manifest, config)
    if spec.match_template:
        labels: list[str] = []
        for rule in _matching_relevance_rules(manifest, effective, states, design="notification"):
            if not rule.label_source:
                continue
            label = " ".join(_resolve(rule.label_source, effective, states, "").split()).strip()
            if label and label not in labels:
                labels.append(label)
        if not labels:
            return None
        if len(labels) == 1:
            joined = labels[0]
        elif len(labels) == 2:
            joined = spec.match_last_separator.join(labels)
        else:
            joined = spec.match_separator.join(labels[:-1]) + spec.match_last_separator + labels[-1]
        text = spec.match_template.replace("{matches}", joined)
    elif spec.template:
        values: dict[str, str] = {}
        for alias, source, fmt, fallback, value_map in spec.sources:
            raw = _resolve_raw(source, effective, states, None)
            if raw not in (None, "") and value_map:
                raw = dict(value_map).get(str(raw), None)
            if raw in (None, ""):
                values[alias] = fallback
                continue
            formatted = _format(str(raw), fmt, timezone_name=timezone_name, language=language)
            values[alias] = formatted if formatted not in (None, "") else fallback
        text = _TEMPLATE_TOKEN.sub(lambda match: values.get(match.group(1), spec.fallback), spec.template)
    elif spec.text_source:
        text = _resolve(spec.text_source, effective, states, spec.fallback)
    else:
        text = spec.text
    text = " ".join(str(text or "").split()).strip()
    if not text:
        return None
    return OverviewNotification(kind=spec.kind, source=spec.source_label, text=text[:180])



def _entity_timestamp(entity: EntityState | None, timezone_name: str) -> datetime | None:
    if entity is None:
        return None
    raw = str(entity.last_updated or entity.last_changed or "").strip()
    if not raw:
        return None
    dt = _parse_datetime(raw, timezone_name)
    if dt is None:
        return None
    if dt.tzinfo is None:
        try:
            dt = dt.replace(tzinfo=ZoneInfo(str(timezone_name or "Europe/Berlin")))
        except Exception:
            pass
    return dt


def module_notification_updated_at(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                                   states: Mapping[str, EntityState], *,
                                   timezone_name: str = "Europe/Berlin") -> datetime | None:
    """Best timestamp for the active compact notification of an API-2 module.

    Only entities that actually participate in the notification contract are
    considered. This keeps "newest notification wins" independent from the
    visual Overview/CURNT module order and avoids unrelated module sensors
    accidentally making an old notification look new.
    """
    spec = getattr(manifest, "notification", None)
    if spec is None:
        return None
    effective = effective_module_config(manifest, config)
    sources: list[str] = []

    # Relevance owns whether the notification is currently active. Include the
    # source that matched and its optional label source in the timestamp set.
    for rule in _relevance_rules_for(manifest, "notification"):
        sources.append(str(rule.source or ""))
        if getattr(rule, "label_source", ""):
            sources.append(str(rule.label_source))

    # Include all sources that build the actual notification text.
    if getattr(spec, "text_source", ""):
        sources.append(str(spec.text_source))
    for _alias, source, _fmt, _fallback, _value_map in getattr(spec, "sources", ()):
        sources.append(str(source or ""))

    timestamps: list[datetime] = []
    seen: set[str] = set()
    for source in sources:
        if not source.startswith("entity."):
            continue
        parts = source.split(".")
        if len(parts) < 2:
            continue
        key = parts[1]
        if key in seen:
            continue
        seen.add(key)
        entity = _entity_for(key, effective, states)
        stamp = _entity_timestamp(entity, timezone_name)
        if stamp is not None:
            timestamps.append(stamp)
    return max(timestamps) if timestamps else None

def module_led_effect(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                      states: Mapping[str, EntityState]) -> str:
    """Resolve the manifest-owned semantic LED effect without hardware I/O."""
    rule = getattr(manifest, "led_state", None)
    if rule is not None and rule.source:
        value = _resolve(rule.source, effective_module_config(manifest, config), states, "")
        return dict(rule.effect_map).get(value, rule.fallback_effect)
    return str(getattr(manifest, "led_effect", "") or "")

def module_hue_effect(manifest, config, states):
    """Independent, declarative light intent; no GPIO or API calls."""
    rule = getattr(manifest, 'hue_state', None)
    if rule is not None:
        value = _resolve(rule.source, effective_module_config(manifest, config), states, '')
        return dict(rule.effect_map).get(value, rule.fallback_effect)
    return str(getattr(manifest, 'hue_effect', '') or '')


def module_is_relevant(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                       states: Mapping[str, EntityState], *, design: str = "") -> bool:
    effective = effective_module_config(manifest, config)
    structured = _relevance_rules_for(manifest, design)
    if structured:
        return bool(_matching_relevance_rules(manifest, effective, states, design=design))
    base = str(getattr(manifest, "relevance_when", "") or "")
    if manifest.api_version >= 2:
        if str(design).lower() == "curnt":
            rule = str(getattr(manifest, "relevance_curnt_when", "") or base)
        else:
            rule = str(getattr(manifest, "relevance_overview_when", "") or base)
    else:
        rule = base
    return _truthy(rule, effective, states)


def custom_module_visibility(manifest: DeclarativeModuleManifest, config: Mapping[str, object]) -> tuple[str, ...]:
    """User-owned Overview membership for API modules."""
    raw = config.get("visibility", ("morning", "day", "evening"))
    if not isinstance(raw, (list, tuple)):
        raw = ("morning", "day", "evening")
    return tuple(
        view for view in ("morning", "day", "evening")
        if view in {str(item) for item in raw}
    )


def _custom_module_base_eligible(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                                 states: Mapping[str, EntityState], *, design: str, view: str) -> bool:
    """Shared conditions/relevance evaluation for visual and notification outputs."""
    effective = effective_module_config(manifest, config)
    if not bool(effective.get("enabled", False)):
        return False
    raw_conditions = effective.get("conditions", [])
    if not evaluate_conditions(
        raw_conditions if isinstance(raw_conditions, (list, tuple)) else (), states,
        logic=str(effective.get("condition_logic", "and")),
    ).matched:
        return False
    return module_is_relevant(manifest, effective, states, design=design)


def custom_module_is_eligible(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                              states: Mapping[str, EntityState], *, design: str, view: str) -> bool:
    """Single visual eligibility contract for API modules across presentation and rendering."""
    effective = effective_module_config(manifest, config)
    channel = "curnt" if design == "curnt" else "overview"
    if not output_enabled(effective, custom_output_capabilities(manifest), channel):
        return False
    if manifest.api_version >= 2 and design != "curnt" and str(view) not in set(custom_module_visibility(manifest, effective)):
        return False
    return _custom_module_base_eligible(manifest, effective, states, design=design, view=view)


def custom_module_notification_is_eligible(manifest: DeclarativeModuleManifest, config: Mapping[str, object],
                                           states: Mapping[str, EntityState], *, design: str, view: str) -> bool:
    """Notification channel eligibility using the same conditions/relevance engine."""
    effective = effective_module_config(manifest, config)
    if not output_enabled(effective, custom_output_capabilities(manifest), "notification"):
        return False
    # Overview view membership still scopes an Overview notification. CURNT Mode
    # has no morning/day/evening visual membership of its own.
    if manifest.api_version >= 2 and design != "curnt" and str(view) not in set(custom_module_visibility(manifest, effective)):
        return False
    return _custom_module_base_eligible(manifest, effective, states, design=design, view=view)


def _element_size(element: LayoutElement) -> int:
    return int(_ROLE_SIZES.get(element.role, element.size))


def _font(canvas: Canvas, element: LayoutElement):
    size = _element_size(element)
    bold = bool(element.bold or element.role in {"hero", "title", "heading"})
    if size <= 16:
        return canvas.fonts.small_bold(size) if bold else canvas.fonts.small_regular(size)
    return canvas.fonts.bold(size) if bold else canvas.fonts.regular(size)


def _wrap(canvas: Canvas, text: str, font, width: int, max_lines: int) -> list[str]:
    if not text or width <= 0:
        return []
    lines: list[str] = []
    for paragraph in str(text).splitlines() or [str(text)]:
        words = paragraph.split()
        if not words:
            if len(lines) < max_lines:
                lines.append("")
            continue
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            box = canvas.draw.textbbox((0, 0), candidate, font=font)
            if box[2] - box[0] <= width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
                if len(lines) >= max_lines:
                    break
        if current and len(lines) < max_lines:
            lines.append(current)
        if len(lines) >= max_lines:
            break
    return lines[:max_lines]

def _dimension_pixels(spec: str, total: int) -> int | None:
    value = str(spec or "auto").strip().lower()
    if value in {"auto", "fill"} or value.endswith("fr"):
        return None
    if value.endswith("%"):
        try:
            return max(0, min(total, round(total * float(value[:-1]) / 100.0)))
        except ValueError:
            return None
    try:
        return max(0, min(total, int(float(value))))
    except ValueError:
        return None


def _axis_sizes(children: tuple[LayoutElement, ...], total: int, gap: int, *, horizontal: bool) -> list[int]:
    if not children:
        return []
    available = max(0, total - gap * max(0, len(children) - 1))
    specs = [child.width if horizontal else child.height for child in children]
    fixed = [_dimension_pixels(spec, available) for spec in specs]
    used = sum(value or 0 for value in fixed)
    remaining = max(0, available - used)
    weights: list[float] = []
    for spec, px in zip(specs, fixed):
        if px is not None:
            weights.append(0.0)
            continue
        raw = str(spec or "auto").strip().lower()
        if raw.endswith("fr"):
            try:
                weights.append(max(0.01, float(raw[:-2] or 1)))
            except ValueError:
                weights.append(1.0)
        else:
            # In a horizontal container auto/fill children share the row.
            # In a vertical container auto is natural height; caller replaces it.
            weights.append(1.0)
    total_weight = sum(weights)
    sizes: list[int] = []
    for px, weight in zip(fixed, weights):
        if px is not None:
            sizes.append(px)
        elif total_weight:
            sizes.append(round(remaining * weight / total_weight))
        else:
            sizes.append(0)
    # absorb rounding error in the last flexible child
    delta = available - sum(sizes)
    for index in range(len(sizes) - 1, -1, -1):
        if fixed[index] is None:
            sizes[index] += delta
            break
    return sizes


def _vertical_sizes(children: tuple[LayoutElement, ...], natural: list[int], total: int, gap: int) -> list[int]:
    """Allocate vertical container height while keeping auto children natural."""
    if not children:
        return []
    available = max(0, total - gap * max(0, len(children) - 1))
    sizes = [0] * len(children)
    flexible: list[tuple[int, float]] = []
    used = 0
    for index, (child, natural_height) in enumerate(zip(children, natural)):
        spec = str(child.height or "auto").strip().lower()
        if spec == "auto":
            sizes[index] = natural_height
            used += natural_height
            continue
        px = _dimension_pixels(spec, available)
        if px is not None:
            sizes[index] = px
            used += px
            continue
        if spec.endswith("fr"):
            try:
                weight = max(0.01, float(spec[:-2] or 1))
            except ValueError:
                weight = 1.0
        else:
            weight = 1.0
        flexible.append((index, weight))
    remaining = max(0, available - used)
    total_weight = sum(weight for _, weight in flexible)
    for index, weight in flexible:
        sizes[index] = round(remaining * weight / total_weight) if total_weight else 0
    if flexible:
        delta = available - sum(sizes)
        sizes[flexible[-1][0]] += delta
    return sizes


def _measure_leaf(canvas: Canvas, element: LayoutElement, value: str, width: int, *, asset_root: Path, config, states, height_hint: int | None = None) -> int:
    size = _element_size(element)
    if element.type == "image":
        return _measure_image(element, asset_root, config, states, width, height_hint)
    if element.type == "spacer":
        return max(1, size)
    if element.type == "divider":
        return max(2, size // 5)
    if element.type in {"row", "entity_value"}:
        return size + 8
    font = _font(canvas, element)
    line_limit = element.max_items if element.type == "list" else element.max_lines
    lines = _wrap(canvas, value, font, width, line_limit)
    return max(0, len(lines) * (size + 6))


def _visible_children(element: LayoutElement, config, states) -> tuple[LayoutElement, ...]:
    return tuple(child for child in element.children if _truthy(child.when, config, states))


def _measure_element(canvas: Canvas, element: LayoutElement, config, states, width: int,
                     timezone_name: str, language: str, height_hint: int | None = None, *, asset_root: Path) -> int:
    if not _truthy(element.when, config, states):
        return 0
    value = _element_value(
        element, config, states,
        timezone_name=timezone_name, language=language,
    )
    if element.type not in {"container", "group"}:
        return _measure_leaf(canvas, element, value, width, asset_root=asset_root, config=config, states=states, height_hint=height_hint)

    children = _visible_children(element, config, states)
    if not children:
        return 0
    gap = element.gap
    if element.direction == "horizontal":
        widths = _axis_sizes(children, width, gap, horizontal=True)
        heights = [
            _measure_element(canvas, child, config, states, child_width, timezone_name, language, height_hint, asset_root=asset_root)
            for child, child_width in zip(children, widths)
        ]
        natural = max(heights, default=0)
    else:
        natural_heights = [
            _measure_element(canvas, child, config, states, width, timezone_name, language, height_hint, asset_root=asset_root)
            for child in children
        ]
        natural = sum(natural_heights) + gap * max(0, len(children) - 1)

    explicit = _dimension_pixels(element.height, height_hint or natural)
    if str(element.height).lower() == "fill" and height_hint is not None:
        return height_hint
    return explicit if explicit is not None else natural


def _draw_text_box(canvas: Canvas, element: LayoutElement, value: str, x: int, y: int, width: int) -> int:
    size = _element_size(element)
    font = _font(canvas, element)
    line_limit = element.max_items if element.type == "list" else element.max_lines
    lines = _wrap(canvas, value, font, width, line_limit)
    cursor = y
    for line in lines:
        box = canvas.draw.textbbox((0, 0), line, font=font)
        line_width = box[2] - box[0]
        align = element.align
        if align == "center":
            tx = x + max(0, (width - line_width) // 2)
        elif align == "right":
            tx = x + max(0, width - line_width)
        else:
            tx = x
        canvas.draw.text((tx, cursor), line, font=font, fill=0)
        cursor += size + 6
    return cursor - y


def _render_leaf(canvas: Canvas, element: LayoutElement, value: str, x: int, y: int, width: int, *, asset_root: Path, config, states, height: int) -> int:
    size = _element_size(element)
    if element.type == "image":
        return _render_image(canvas, element, asset_root, config, states, x, y, width, height)
    if element.type == "spacer":
        return max(1, size)
    if element.type == "divider":
        yy = y + max(1, size // 10)
        canvas.draw.line((x, yy, x + width, yy), fill=0, width=2)
        return max(2, size // 5)
    if element.type in {"row", "entity_value"}:
        label = element.label or ("Wert" if element.type == "entity_value" else "")
        lf = canvas.fonts.regular(size)
        rf = canvas.fonts.bold(size)
        canvas.draw.text((x, y), label, font=lf, fill=0)
        box = canvas.draw.textbbox((0, 0), value, font=rf)
        canvas.draw.text((x + max(0, width - (box[2] - box[0])), y), value, font=rf, fill=0)
        return size + 8
    return _draw_text_box(canvas, element, value, x, y, width)


def _render_element(canvas: Canvas, element: LayoutElement, config, states,
                    x: int, y: int, width: int, height: int,
                    timezone_name: str, language: str, *, asset_root: Path) -> int:
    if not _truthy(element.when, config, states):
        return 0
    value = _element_value(
        element, config, states,
        timezone_name=timezone_name, language=language,
    )

    if element.type not in {"container", "group"}:
        return _render_leaf(canvas, element, value, x, y, width, asset_root=asset_root, config=config, states=states, height=height)

    children = _visible_children(element, config, states)
    if not children:
        return 0
    gap = element.gap

    if element.direction == "horizontal":
        widths = _axis_sizes(children, width, gap, horizontal=True)
        natural_heights = [
            _measure_element(canvas, child, config, states, child_width, timezone_name, language, height, asset_root=asset_root)
            for child, child_width in zip(children, widths)
        ]
        row_height = height if str(element.height).lower() != "auto" else max(natural_heights, default=0)
        cursor_x = x
        for child, child_width, natural_h in zip(children, widths, natural_heights):
            child_h = row_height if str(child.height).lower() == "fill" else natural_h
            if element.align == "center":
                child_y = y + max(0, (row_height - child_h) // 2)
            elif element.align == "right":  # "end" equivalent on cross axis
                child_y = y + max(0, row_height - child_h)
            else:
                child_y = y
            _render_element(canvas, child, config, states, cursor_x, child_y, child_width, child_h, timezone_name, language, asset_root=asset_root)
            cursor_x += child_width + gap
        return row_height

    natural_heights = [
        _measure_element(canvas, child, config, states, width, timezone_name, language, height, asset_root=asset_root)
        for child in children
    ]
    natural_total = sum(natural_heights) + gap * max(0, len(children) - 1)
    container_height = height if str(element.height).lower() != "auto" else natural_total
    has_flexible_height = any(str(child.height).lower() != "auto" for child in children)
    allocated_heights = (
        _vertical_sizes(children, natural_heights, container_height, gap)
        if has_flexible_height else natural_heights
    )
    content_height = sum(allocated_heights) + gap * max(0, len(children) - 1)
    if element.justify == "center":
        cursor_y = y + max(0, (container_height - content_height) // 2)
        actual_gap = gap
    elif element.justify == "end":
        cursor_y = y + max(0, container_height - content_height)
        actual_gap = gap
    elif element.justify == "space_between" and len(children) > 1 and not has_flexible_height:
        cursor_y = y
        actual_gap = max(gap, (container_height - sum(allocated_heights)) // (len(children) - 1))
    else:
        cursor_y = y
        actual_gap = gap

    for child, natural_h in zip(children, allocated_heights):
        child_width = _dimension_pixels(child.width, width)
        if child_width is None:
            child_width = width
        child_width = min(width, child_width)
        if element.align == "center":
            child_x = x + max(0, (width - child_width) // 2)
        elif element.align == "right":
            child_x = x + max(0, width - child_width)
        else:
            child_x = x
        # A vertical container's align is inherited by leaf children unless
        # they explicitly request center/right themselves.
        render_child = child
        if child.type not in {"container", "group"} and child.align == "left" and element.align in {"center", "right"}:
            from dataclasses import replace
            render_child = replace(child, align=element.align)
        _render_element(canvas, render_child, config, states, child_x, cursor_y, child_width, natural_h, timezone_name, language, asset_root=asset_root)
        cursor_y += natural_h + actual_gap
    return container_height


def render_declarative_module(canvas: Canvas, manifest: DeclarativeModuleManifest,
                              config: Mapping[str, object], states: Mapping[str, EntityState],
                              design: str = "overview", *,
                              timezone_name: str = "Europe/Berlin", language: str = "de") -> None:
    config = effective_module_config(manifest, config)
    if manifest.api_version >= 2:
        elements = manifest.curnt_layout if design == "curnt" else manifest.overview_layout
    else:
        elements = manifest.layout

    content_width = WIDTH - 2 * MARGIN
    for element in elements:
        if not _truthy(element.when, config, states):
            continue

        # Historical flat elements preserve their old Canvas path exactly unless
        # they use one of the API-2 layout extensions.
        extended = (
            element.type in {"container", "group", "image", "list"}
            or element.role
            or element.template
            or element.align != "left"
            or element.width != "auto"
            or element.height != "auto"
        )
        if not extended:
            value = _element_value(
                element, config, states,
                timezone_name=timezone_name, language=language,
            )
            if element.type == "title":
                canvas.title(value or manifest.name, element.size, centered=(design == "overview"))
            elif element.type == "text":
                canvas.text(value, size=element.size, bold=element.bold, max_lines=element.max_lines)
            elif element.type == "entity_value":
                canvas.row(element.label or "Wert", value, element.size)
            elif element.type == "row":
                canvas.row(element.label, value, element.size)
            elif element.type == "divider":
                canvas.rule()
            elif element.type == "spacer":
                canvas.y += max(1, element.size)
            continue

        remaining = max(0, CONTENT_BOTTOM - canvas.y)
        measured = _measure_element(
            canvas, element, config, states, content_width,
            timezone_name, language, remaining, asset_root=manifest.path,
        )
        requested_height = remaining if str(element.height).lower() == "fill" else min(remaining, measured)
        used = _render_element(
            canvas, element, config, states,
            MARGIN, canvas.y, content_width, requested_height,
            timezone_name, language, asset_root=manifest.path,
        )
        canvas.y += min(remaining, used)
