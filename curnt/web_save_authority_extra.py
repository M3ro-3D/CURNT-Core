"""Authority checks for the web configuration save pipeline.

These checks are intentionally independent of form field presence: hidden or
stale browser controls must not authorize writes to another configuration owner.
"""
from __future__ import annotations


def may_write_display_config(scopes: list[str]) -> bool:
    """Presentation/module edits and semantic button actions own DisplayConfig."""
    return any(scope in {"display", "buttons", "display_geometry", "display_enabled"} or scope.startswith(("module:", "module_switch:")) for scope in scopes)
