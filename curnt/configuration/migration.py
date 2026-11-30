from __future__ import annotations

from copy import deepcopy
from typing import Any

CURRENT_CONFIG_VERSION = 6
from curnt.configuration.schema import SCHEMA_GENERATION


def migrate_config(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize only the current CURNT configuration contract.

    CURNT has no installed pre-Generation-2 clients to migrate. Explicit older
    versions/generations are rejected instead of silently reviving old schema
    semantics. Missing metadata is treated as current for internally assembled
    effective/test mappings.
    """
    result = deepcopy(data)
    raw_version = result.get("config_version")
    if raw_version is not None:
        try:
            version = int(raw_version)
        except (TypeError, ValueError) as error:
            raise ValueError("Ungültige CURNT-Konfigurationsversion.") from error
        if version != CURRENT_CONFIG_VERSION:
            raise ValueError(
                f"Nicht unterstützte CURNT-Konfigurationsversion {version}; "
                f"erwartet wird {CURRENT_CONFIG_VERSION}."
            )
    raw_generation = result.get("schema_generation")
    if raw_generation is not None:
        try:
            generation = int(raw_generation)
        except (TypeError, ValueError) as error:
            raise ValueError("Ungültige CURNT-Schema-Generation.") from error
        if generation != SCHEMA_GENERATION:
            raise ValueError(
                f"Nicht unterstützte CURNT-Schema-Generation {generation}; "
                f"erwartet wird {SCHEMA_GENERATION}."
            )
    # Materialize the former shared module order into the two current owners.
    # The legacy key is then removed from the effective configuration so it can
    # no longer act as a second runtime truth.
    display = result.get("display_design")
    if isinstance(display, dict):
        legacy_order = display.get("module_order")
        if isinstance(legacy_order, list):
            legacy = [str(item).strip() for item in legacy_order if str(item).strip()]
            if not isinstance(display.get("overview_slots"), list):
                overview = (["weather"] if "weather" in legacy else []) + [mid for mid in legacy if mid != "weather"]
                display["overview_slots"] = [[mid] for mid in overview]
            curnt = result.setdefault("curnt_mode", {})
            if isinstance(curnt, dict) and not isinstance(curnt.get("module_order"), list):
                order = list(legacy)
                default_module = str(curnt.get("default_module", "weather") or "weather").strip()
                if default_module in order:
                    order = [mid for mid in order if mid != default_module] + [default_module]
                curnt["module_order"] = order
            display.pop("module_order", None)

    # Materialize the former boolean SK6812 baseline selector into the current
    # baseline pattern owner.  An explicitly configured current pattern always
    # wins; the old key is removed so hardware/runtime cannot reinterpret it.
    backlight = result.get("backlight")
    if isinstance(backlight, dict) and "use_every_second_led" in backlight:
        if "baseline_led_pattern" not in backlight:
            backlight["baseline_led_pattern"] = (
                "alternate" if bool(backlight.get("use_every_second_led")) else "all"
            )
        backlight.pop("use_every_second_led", None)

    # Overview date is structural and always visible. The former joint
    # show_datetime switch now migrates to the time-only user preference.
    views = result.get("views")
    if isinstance(views, dict):
        day = views.get("day")
        if isinstance(day, dict):
            if "show_time" not in day and "show_datetime" in day:
                day["show_time"] = bool(day.get("show_datetime", True))
            day.pop("show_datetime", None)

    modules = result.get("modules")
    if isinstance(modules, dict):
        warnings = modules.get("warnings")
        if isinstance(warnings, dict):
            outputs = warnings.get("outputs")
            if isinstance(outputs, list) and "overview" in outputs and "notification" not in outputs:
                # rc33-rc36 exposed NINA as an Overview output even though the
                # product semantics were already notification-only. Preserve
                # the user's enabled warning behaviour while correcting the
                # channel ownership. An explicitly empty list remains empty.
                warnings["outputs"] = [item for item in outputs if item != "overview"] + ["notification"]

        meshcore = modules.get("meshcoretastic")
        if isinstance(meshcore, dict):
            # rc12-rc20 exposed MeshCoreTastic only through the shared
            # notification channel even though the product contract places its
            # message list in a normal Overview slot. Those releases therefore
            # persisted outputs=["notification"] on every save. Convert that
            # obsolete channel ownership once in the effective config. An empty
            # list remains an intentional opt-out.
            outputs = meshcore.get("outputs")
            if isinstance(outputs, list) and outputs and "overview" not in outputs:
                legacy = [str(item) for item in outputs]
                if set(legacy).issubset({"notification"}):
                    meshcore["outputs"] = ["overview"]
            # rc23 introduced a second MeshCore-only CURNT checkbox although the
            # shared output contract already owns this choice. Preserve that
            # user's choice once by folding it into outputs; runtime/UI no longer
            # read the legacy key.
            outputs = meshcore.get("outputs")
            if isinstance(outputs, list) and "show_curnt_on_message" in meshcore:
                normalized = [str(item) for item in outputs if str(item) in {"overview", "curnt", "notification"}]
                if bool(meshcore.get("show_curnt_on_message")) and "curnt" not in normalized:
                    normalized.append("curnt")
                if not bool(meshcore.get("show_curnt_on_message")):
                    normalized = [item for item in normalized if item != "curnt"]
                meshcore["outputs"] = normalized
                meshcore.pop("show_curnt_on_message", None)
            if "message_visibility_mode" in meshcore:
                meshcore.setdefault("message_ack_enabled", str(meshcore.get("message_visibility_mode", "timer")).strip().lower() == "ack")
                meshcore.pop("message_visibility_mode", None)

    result["config_version"] = CURRENT_CONFIG_VERSION
    result["schema_generation"] = SCHEMA_GENERATION
    return result
