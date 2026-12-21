from __future__ import annotations

import logging
import os
import time

from curnt import web_setup as _ws
from curnt.web_context import device_context, store_for
from curnt.web_get import WebGetMixin
from curnt.web_http import WebHTTPMixin
from curnt.web_post import WebPostMixin
from curnt.web_setup_aux_views import render_master_system_page, render_diagnostics
from curnt.ha_connection import ping_api
from curnt.web_setup_cache import ha_entity_cache_recent
from curnt.features import home_assistant_enabled

BaseHTTPRequestHandler = _ws.BaseHTTPRequestHandler
CONFIG_PATH = _ws.CONFIG_PATH
HA_PAGE_STATUS = _ws.HA_PAGE_STATUS
SESSIONS = _ws.SESSIONS
SESSION_COOKIE = _ws.SESSION_COOKIE
_first = _ws._first
html = _ws.html
load_ha_entity_cache = _ws.load_ha_entity_cache
load_ha_runtime_status = _ws.load_ha_runtime_status
read_private = _ws.read_private
render_page = _ws.render_page
simple_entities = _ws.simple_entities
analyze_states = _ws.analyze_states
analyze_transport_states = _ws.analyze_transport_states
translate_html = _ws.translate_html
urllib = _ws.urllib


def _start_ha_connected(base_data: dict) -> bool:
    """Resolve Start-page HA health without enumerating HA entities."""
    if not home_assistant_enabled(base_data):
        return True
    runtime_status = load_ha_runtime_status()
    if bool(runtime_status.get("connected", False)) or ha_entity_cache_recent(300):
        return True
    try:
        ha_url, ha_token = _ws.credentials(base_data)
    except Exception:
        return False
    return ping_api(ha_url, ha_token, user_agent=f"CURNT/{_ws.VERSION}", timeout=2.0)


class Handler(WebHTTPMixin, WebGetMixin, WebPostMixin, BaseHTTPRequestHandler):
    _translate_html = staticmethod(translate_html)
    _sessions = SESSIONS
    _session_cookie = SESSION_COOKIE
    _first_value = staticmethod(_first)

    def current_page(self, message: str = "", active_page: str | None = None, current_device_id: str | None = None) -> str:
        diagnostic = os.environ.get("CURNT_WEB_PAGE_TIMING", "").lower() in {"1", "true", "yes"}
        started = time.perf_counter()
        checkpoints = []
        def mark(stage):
            if diagnostic:
                checkpoints.append((stage, round((time.perf_counter() - started) * 1000, 1)))
        session = self.session()
        base_data = read_private()
        mark("session_and_config")
        store = store_for(CONFIG_PATH)
        if store.local_role() in {"satellite", "standby"}:
            from curnt.web_setup_views import render_satellite_page
            return render_satellite_page(base_data, session.username, session.csrf_token, message)
        referer = self.headers.get("Referer", "")
        referer_query = urllib.parse.parse_qs(urllib.parse.urlparse(referer).query)
        if active_page is None:
            active_page = str(getattr(self, "_curnt_return_page", "") or (referer_query.get("page") or ["start"])[0])
        if current_device_id is None:
            current_device_id = str(getattr(self, "_curnt_return_device", "") or (referer_query.get("device") or [""])[0])
        from curnt import web_badgeware
        if str(current_device_id or "").startswith(web_badgeware.PREFIX):
            key = current_device_id[len(web_badgeware.PREFIX):]
            if key in web_badgeware.items(store.private_dir / "tufty_music.json") and store.local_role() in {"active", "standalone"}:
                from curnt.web_setup_view_impl import render_page as render_badgeware_page
                _, data = device_context(CONFIG_PATH, base_data)
                states, _ = load_ha_entity_cache() if home_assistant_enabled(base_data) and active_page in {"applications", "applications_print", "applications_room", "applications_timer"} else ([], None)
                return render_badgeware_page(message=message, data=data, username=session.username,
                    csrf_token=session.csrf_token, active_page=active_page if active_page in {"applications", "device", "applications_print", "applications_room", "applications_timer"} else "applications", badgeware_key=key, ha_states=states)
            # Fall through to strict unknown-device handling; never use a Node's configuration.
        if active_page == "design":
            active_page = "display"
        if active_page not in {"start", "display", "hardware", "buttons", "multi", "system", "device", "apps", "modules", "diagnostics", "developer", "music", "integrations", "rooms", "speakers", "printers", "ir-bridges", "av"}:
            active_page = "start"
        try:
            selected, data = device_context(CONFIG_PATH, base_data, current_device_id)
        except KeyError:
            requested = str(current_device_id or "").strip() or "unbekannt"
            return translate_html(
                '<!doctype html><html><head><meta charset="utf-8"><title>CURNT.</title></head>'
                f'<body><main><h1>CURNT.</h1><p>Das ausgewählte CURNT <b>{html.escape(requested)}</b> ist nicht mehr verfügbar.</p>'
                '<p><a href="/">Zur Geräteauswahl</a></p></main></body></html>'
            )
        current_device_id = selected.device_id
        mark("device_context")
        from curnt.edition import is_core
        if is_core():
            if not selected.local:
                raise KeyError('Core unterstützt in diesem Teststand keine Display-Nodes.')
            active_page = {'device':'multi','diagnostics':'system','developer':'system'}.get(active_page,active_page)
            if active_page not in {'start','multi','system','music','integrations','rooms','speakers','printers','ir-bridges','av'}:
                active_page = 'start'
            if active_page in {'start','multi'}:
                return render_page(message=message, data=data, username=session.username,
                    csrf_token=session.csrf_token, active_page=active_page, current_device_id=current_device_id)
        if not selected.local and active_page in {"start", "system", "apps", "integrations", "rooms", "speakers", "printers", "ir-bridges", "av"}:
            active_page = "diagnostics"
        if active_page == "display" and not selected.local:
            from curnt.gen2.capabilities import NodeCapabilities
            display = NodeCapabilities.from_raw(selected.capabilities).display
            if not (display.panel or (display.width > 0 and display.height > 0)):
                active_page = "diagnostics"
        if active_page == "developer":
            from curnt.web_developer import allowed, render_developer_page
            if allowed(store.local_role(), selected.local):
                return render_developer_page(data, session.username, session.csrf_token, current_device_id)
            active_page = "diagnostics"
        if active_page == "diagnostics":
            return render_diagnostics(base_data, session.username, session.csrf_token, message,
                                      current_device_id=current_device_id)
        common = dict(
            message=message, data=data, csrf_token=session.csrf_token, username=session.username,
            active_page=active_page, current_device_id=current_device_id,
        )
        if active_page == "av":
            if not selected.local or store.local_role() not in {"active","standalone"}:raise KeyError("AV is master-only")
            from curnt import web_av
            from curnt.web_setup_view_impl import render_page as shell
            query=urllib.parse.parse_qs(urllib.parse.urlparse(getattr(self,"path","")).query)
            if hasattr(self,"_curnt_av_room"):query["room"]=[self._curnt_av_room]
            body=web_av.render_content(store.private_dir / "tufty_music.json",base_data,session.csrf_token,query,message,bool(message))
            return shell(**common,auxiliary_body=body)
        if active_page == "music" and not is_core():
            # Old bookmarks enter this device’s Spotify module, not a second output owner.
            active_page = "modules"
            common["active_page"] = active_page
            legacy_music = True
        else:
            legacy_music = False
        if active_page == "music" and is_core():
            active_page = "integrations"
        if active_page == "integrations" and (not selected.local or store.local_role() not in {"active", "standalone"}):
            raise KeyError("Integrations are master-only")
        if active_page in {"system", "integrations"}:
            return render_master_system_page(
                data, session.username, session.csrf_token, message, current_device_id=current_device_id, session_id=self.session_id(), integrations=active_page == "integrations"
            )
        initial_module = ""
        if active_page == "modules":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(getattr(self, "path", "")).query)
            initial_module = "spotify" if legacy_music else (query.get("edit_module") or [""])[0]
        if active_page in {"hardware", "buttons", "multi", "system", "device", "start", "apps", "rooms", "speakers", "printers", "ir-bridges", "av"}:
            page_ha_connected = None
            if active_page == "start" and store_for(CONFIG_PATH).local_role() not in {"satellite", "standby"}:
                page_ha_connected = _start_ha_connected(base_data)
            room_states = load_ha_entity_cache()[0] if active_page in {"rooms", "speakers", "printers", "ir-bridges", "av"} and home_assistant_enabled(base_data) else []
            result = render_page(entities=[], ha_states=room_states, ha_connected=page_ha_connected, **common, initial_module=initial_module)
            mark("render_page")
            if diagnostic:
                logging.getLogger("curnt.web.timing").warning("FLOW_TIMING page=%s device=%s checkpoints=%s html_bytes=%s", active_page, current_device_id, checkpoints, len(result.encode("utf-8")))
            return result
        if home_assistant_enabled(base_data):
            states, cache_updated_at = load_ha_entity_cache()
        else:
            states, cache_updated_at = [], None
        mark("load_ha_entity_cache")
        entities = simple_entities(states)
        discovery = analyze_states(states)
        mark("analyze_ha_states")
        selected_transport = str(dict(data.get("entities", {})).get("public_transport", ""))
        if not selected_transport:
            candidate = discovery.best("public_transport")
            selected_transport = candidate.entity_id if candidate else ""
        transport_setup = analyze_transport_states(states, selected_transport)
        mark("analyze_transport")
        result = render_page(
            entities=entities, discovery=discovery, transport_setup=transport_setup, ha_states=states,
            ha_connected=HA_PAGE_STATUS.get("connected"), ha_cache_updated_at=cache_updated_at, initial_module=initial_module, **common,
        )
        mark("render_page")
        if diagnostic:
            logging.getLogger("curnt.web.timing").warning("FLOW_TIMING page=%s device=%s checkpoints=%s ha_states=%s html_bytes=%s", active_page, current_device_id, checkpoints, len(states), len(result.encode("utf-8")))
        return result

    def do_GET(self):
        from curnt.tufty_tls import allowed
        from curnt.web_remote import dispatch, direct_web_bearer
        if self.path.split('?',1)[0].startswith('/remote'):
            if dispatch(self,'GET',CONFIG_PATH,store_for(CONFIG_PATH).local_role(),super().do_GET): return
        if not allowed(self, 'GET'): return
        if self.path.startswith('/api/tufty/') and direct_web_bearer(self,CONFIG_PATH):
            self.close_connection=True; self.send_json({'error':'web_session_required'},403); return
        super().do_GET()

    def do_POST(self):
        from curnt.tufty_tls import allowed
        from curnt.web_remote import dispatch, direct_web_bearer
        if self.path.split('?',1)[0].startswith('/remote'):
            if dispatch(self,'POST',CONFIG_PATH,store_for(CONFIG_PATH).local_role(),super().do_POST): return
        if not allowed(self, 'POST'): return
        if self.path.startswith('/api/tufty/') and direct_web_bearer(self,CONFIG_PATH):
            self.close_connection=True; self.send_json({'error':'web_session_required'},403); return
        super().do_POST()

    def do_HEAD(self):
        from curnt.tufty_tls import allowed
        if not allowed(self, 'HEAD'): return
        if self.path.startswith('/api/tufty/timer/chime/'):
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                self.send_error(403); return
            from curnt.services.tufty_timer_audio import serve_chime
            serve_chime(self, CONFIG_PATH.parent / 'tufty_music.json',head_only=True)
            return
        self.send_error(405)

    def log_message(self, format_string: str, *args: object) -> None:
        line = format_string % args
        if '/api/tufty/timer/chime/' in line:
            import re
            line = re.sub(r'/api/tufty/timer/chime/[^ "?]+', '/api/tufty/timer/chime/[redacted]', line)
        if "/system/spotify/callback?" in line:
            import re
            line = re.sub(r'(/system/spotify/callback)\?[^ "]+', r"\1?[redacted]", line)
        print("[web-setup] " + line)
