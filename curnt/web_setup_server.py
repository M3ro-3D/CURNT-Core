"""Stable public facade for the CURNT web setup HTTP handler.

The implementation lives in :mod:`curnt.web_setup_server_impl` so the HTTP
surface remains small while the implementation can be
maintained in focused modules.
"""
from curnt.web_setup_server_impl import Handler

__all__ = ["Handler"]
