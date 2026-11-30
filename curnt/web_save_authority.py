"""Explicit ownership checks for the CURNT configuration save path."""
from __future__ import annotations


def may_update_module_switch(scopes: list[str], module_id: str) -> bool:
    """A presence marker is not permission to edit an unrelated module."""
    return "display" in scopes or f"module:{module_id}" in scopes or f"module_switch:{module_id}" in scopes


def may_update_device_identity(scopes: list[str]) -> bool:
    """Global system edits must never implicitly rename the selected node."""
    return "device" in scopes
