from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ModuleValidationIssue:
    path: str
    message: str
    severity: str = "error"


@dataclass
class ModuleValidationResult:
    issues: list[ModuleValidationIssue] = field(default_factory=list)
    manifest: "DeclarativeModuleManifest | None" = None

    @property
    def valid(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    def add(self, path: str, message: str, severity: str = "error") -> None:
        self.issues.append(ModuleValidationIssue(path, message, severity))


@dataclass(frozen=True)
class ConfigField:
    key: str
    label: str
    type: str
    required: bool = False
    description: str = ""
    default: Any = None
    entity_domain: str = ""
    options: tuple[str, ...] = ()





@dataclass(frozen=True)
class PreviewEntity:
    entity_id: str
    state: Any = ""
    attributes: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True)
class LayoutElement:
    type: str
    text: str = ""
    source: str = ""
    label: str = ""
    size: int = 22
    bold: bool = False
    max_lines: int = 1
    when: str = ""
    format: str = ""
    fallback: str = "–"
    # Optional static source-value lookup. Keys and values are manifest data
    # only; unknown keys fall back to ``fallback``.
    value_map: tuple[tuple[str, str], ...] = ()
    # Small, bounded declarative transforms. There is no expression engine.
    transforms: tuple[str, ...] = ()
    template: str = ""
    # alias, source, optional format, fallback, optional static value map
    sources: tuple[tuple[str, str, str, str, tuple[tuple[str, str], ...]], ...] = ()

    # API-2 layout vocabulary. Existing flat modules need none of these and
    # therefore keep their historical rendering unchanged.
    role: str = ""
    align: str = "left"
    direction: str = "vertical"
    justify: str = "start"
    gap: int = 8
    width: str = "auto"
    height: str = "auto"
    children: tuple["LayoutElement", ...] = ()

    # API-2 bundle image/asset vocabulary. Assets are always local files below
    # the module's assets/ directory; dynamic selection only substitutes safe
    # {alias} filename segments from sources.
    asset: str = ""
    fallback_asset: str = ""
    max_width: str = "auto"
    max_height: str = "auto"
    fit: str = "contain"

    # Structured list/array vocabulary. ``source`` resolves to a list. Scalar
    # items are rendered directly; mapping items can be composed with a static
    # item_template and bounded nested object/list item_fields.
    max_items: int = 5
    item_template: str = ""
    item_fields: tuple[tuple[str, str], ...] = ()
    item_separator: str = " · "


@dataclass(frozen=True)
class RemoteAsset:
    id: str
    url: str
    target: str
    sha256: str


@dataclass(frozen=True)
class LedStateRule:
    source: str
    effect_map: tuple[tuple[str, str], ...] = ()
    fallback_effect: str = ""



@dataclass(frozen=True)
class RelevanceRule:
    """Declarative comparison used only for module relevance."""
    source: str
    operator: str = "eq"
    value: object = ""
    label_source: str = ""

@dataclass(frozen=True)
class ModuleNotification:
    """Declarative compact notification shared by Overview and CURNT Mode."""
    kind: str
    source_label: str
    text: str = ""
    text_source: str = ""
    template: str = ""
    sources: tuple[tuple[str, str, str, str, tuple[tuple[str, str], ...]], ...] = ()
    fallback: str = ""
    match_template: str = ""
    match_separator: str = ", "
    match_last_separator: str = " und "


@dataclass(frozen=True)
class DeclarativeModuleManifest:
    path: Path
    id: str
    name: str
    description: str
    version: str
    api_version: int
    stage: str
    author: str
    license: str
    default_visibility_seconds: int
    config_fields: tuple[ConfigField, ...]
    layout: tuple[LayoutElement, ...]
    overview_layout: tuple[LayoutElement, ...] = ()
    curnt_layout: tuple[LayoutElement, ...] = ()
    visibility: tuple[str, ...] = ("morning", "day", "evening")
    relevance_when: str = ""
    relevance_overview_when: str = ""
    relevance_curnt_when: str = ""
    relevance_any: tuple[RelevanceRule, ...] = ()
    relevance_overview_any: tuple[RelevanceRule, ...] = ()
    relevance_curnt_any: tuple[RelevanceRule, ...] = ()
    relevance_notification_any: tuple[RelevanceRule, ...] = ()
    live_capable: bool = False
    live_rule: RelevanceRule | None = None
    live_default_enabled: bool = False
    # Optional API-2 module-owned refresh contract. ``refresh_on_event`` names
    # config fields that resolve to HA entities; changes to those entities ask
    # CURNT to re-evaluate the module. ``refresh_every_minutes`` provides an
    # optional module cadence while the module is the active CURNT focus.
    refresh_on_event: tuple[str, ...] = ()
    refresh_every_minutes: int | None = None
    # User-visible presentation default. It is materialized into DisplayConfig
    # once; after that the stored user value is authoritative.
    auto_foreground_default: bool = False
    # Optional one-time install defaults for normal user-owned Conditions.
    # Each tuple is (config field, attribute, operator, scalar value).
    default_conditions: tuple[tuple[str, str, str, Any], ...] = ()
    default_condition_logic: str = "and"
    led_effect: str = ""
    led_required: bool = False
    led_state: LedStateRule | None = None
    notification: ModuleNotification | None = None
    remote_assets: tuple[RemoteAsset, ...] = ()
    preview_entities: tuple[PreviewEntity, ...] = ()
    preview_config: tuple[tuple[str, Any], ...] = ()
    compatibility_min_curnt: str = ""
    hue_effect: str = ""
    hue_state: LedStateRule | None = None
