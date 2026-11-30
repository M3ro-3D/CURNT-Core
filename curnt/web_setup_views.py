"""Stable view API facade for CURNT's split web views."""
from curnt.web_setup_view_impl import render_page
from curnt.web_setup_aux_views import (
    render_restarting, render_diagnostics, render_satellite_page,
    render_satellite_diagnostics, system_timezone, render_setup_wizard,
    render_login, _module_rules_html, render_master_system_page,
)

__all__ = [
    "render_page", "render_restarting", "render_diagnostics",
    "render_satellite_page", "render_satellite_diagnostics",
    "system_timezone", "render_setup_wizard", "render_login", "_module_rules_html", "render_master_system_page",
]
