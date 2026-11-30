#!/usr/bin/env python3
"""Import/render smoke guards for the port-8080 service."""
import tempfile
from pathlib import Path
from curnt.web_setup import render_login, render_setup_wizard
assert '<html' in render_login().lower()
assert '<html' in render_setup_wizard(0).lower()
from curnt.web_setup_server import Handler
assert Handler is not None
print('web setup import/render smoke: ok')
