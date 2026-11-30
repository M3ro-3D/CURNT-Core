from __future__ import annotations

import base64
import io
import logging
from datetime import datetime

from curnt.content_renderer import RenderServices, render_image
from curnt.models import EntityState
from curnt.services.football_logos import load_football_logo
LOG = logging.getLogger(__name__)



def _apply_custom_preview_fixture(states_raw: list[dict], force_module: str | None, custom_manifests, custom_configs):
    """Fill missing preview-only values without ever overriding live HA data."""
    states = list(states_raw or [])
    configs = {str(key): dict(value) for key, value in dict(custom_configs or {}).items()}
    if not str(force_module or "").startswith("custom_module:"):
        return states, configs
    module_id = str(force_module).split(":", 1)[1]
    manifest = dict(custom_manifests or {}).get(module_id)
    if manifest is None:
        return states, configs
    existing_ids = {str(item.get("entity_id", "")) for item in states if isinstance(item, dict)}
    for item in getattr(manifest, "preview_entities", ()):
        if item.entity_id in existing_ids:
            continue
        states.append({"entity_id": item.entity_id, "state": item.state, "attributes": dict(item.attributes)})
    cfg = dict(configs.get(module_id, {}))
    for key, value in getattr(manifest, "preview_config", ()):
        cfg.setdefault(key, value)
    if cfg:
        configs[module_id] = cfg
    return states, configs


def render_browser_preview(mode: str, data: dict, states_raw: list[dict], view: str = "day", force_module: str | None = None, runtime_kind: str | None = None, *, custom_manifests=None, custom_configs=None, battery_percent: float | None = None) -> str:
    """Render through the same fachlicher content renderer as the runtime.

    Browser preview is only an output adapter: it builds a Canvas and encodes
    the resulting pixels as PNG. Presentation/module drawing is shared.
    """
    try:
        data = dict(data)
        data.setdefault("display_design", {})["mode"] = str(mode).lower()
        states_raw, custom_configs = _apply_custom_preview_fixture(states_raw, force_module, custom_manifests, custom_configs)
        states = {item.entity_id: item for item in (EntityState.from_ha(raw) for raw in states_raw) if item.entity_id}
        now = datetime.now().astimezone().replace(second=0, microsecond=0)
        if force_module:
            kind = f"module_preview:{force_module}"
        elif runtime_kind:
            kind = runtime_kind
        else:
            # The preview toolbar is an explicit user-selected view. It must not
            # be overridden by the current wall-clock runtime selection.
            kind = {"morning": "morning", "day": "day", "evening": "evening", "night": "night"}.get(view, "day")
        image = render_image(
            data, states, kind=kind, view=view, now=now,
            force_module=force_module,
            services=RenderServices(
                football_logo_loader=load_football_logo,
                custom_manifests=custom_manifests or {},
                custom_configs=custom_configs or {},
                battery_percent=battery_percent,
            ),
        )
        out = io.BytesIO()
        image.convert("L").save(out, format="PNG")
        return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    except Exception:
        LOG.exception("Browser-Vorschau konnte nicht gerendert werden.")
        return ""
