from __future__ import annotations

import hmac
import json
import logging
from http.cookies import SimpleCookie
import urllib.parse


class WebHTTPMixin:
    """Small reusable HTTP/session layer for CURNT's stdlib web handlers."""

    _translate_html = staticmethod(lambda value: value)
    _sessions = None
    _session_cookie = "curnt_session"
    _first_value = staticmethod(lambda form, key, default="": (form.get(key) or [default])[0])

    def send_html(self, body: str, status: int = 200, *, cookie: str | None = None) -> None:
        body = self._translate_html(body)
        raw = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            return

    def send_zip(self, payload: bytes, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            return

    def send_csv(self, payload: bytes, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            return

    def send_json(self, payload: object, status: int = 200) -> None:
        path = urllib.parse.urlsplit(getattr(self, 'path', '')).path
        if isinstance(payload, dict) and (status == 200 or (status == 409 and payload.get('error')=='app_not_configured')) and path in {
            '/api/tufty/music/state', '/api/tufty/room/rooms', '/api/tufty/room/state',
            '/api/tufty/print/printers', '/api/tufty/print/state', '/api/tufty/timer/state',
        }:
            # Read the same current master setting as the web UI, not a startup cache.
            from curnt.web_setup import _ui_language
            payload = dict(payload, language='en' if _ui_language().lower() == 'en' else 'de')
            from curnt.web_setup import CONFIG_PATH
            from curnt.services.tufty_power import setting_for_header
            header=getattr(self,'headers',{}).get('Authorization')
            path_settings=CONFIG_PATH.parent / 'tufty_music.json'
            payload['deep_sleep_minutes'] = setting_for_header(path_settings,header)
            from curnt.services.tufty_power import visual_theme_for_header
            payload['tufty_visual_theme']=visual_theme_for_header(path_settings,header)
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError) as exc:
            if getattr(self, 'path', '') in ('/api/tufty/music/state', '/api/tufty/music/command'):
                logging.getLogger('curnt.music_diag').info('MUSIC_DIAG response_body_disconnected type=%s', type(exc).__name__)
            return

    def redirect(self, location: str, *, cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()


    def action_redirect(
        self, message: str, *, page: str | None = None, device: str | None = None, kind: str = "info"
    ) -> None:
        """PRG response for an in-place UI action.

        Mutating web actions return to the user's working context via a 303 GET.
        The result message is kept in the authenticated session, so URLs stay
        clean and browser refresh never re-submits the POST.
        """
        referer = self.headers.get("Referer", "")
        referer_url = urllib.parse.urlparse(referer)
        referer_query = urllib.parse.parse_qs(referer_url.query)
        return_page = str(
            page
            or getattr(self, "_curnt_return_page", "")
            or (referer_query.get("page") or [""])[0]
            or ("diagnostics" if referer_url.path == "/diagnostics" else "module_builder" if referer_url.path == "/modules" else "start")
        )
        return_device = str(
            device
            or getattr(self, "_curnt_return_device", "")
            or (referer_query.get("device") or [""])[0]
        )
        if return_page == "diagnostics":
            path = "/diagnostics"
        elif return_page == "module_builder":
            path = "/modules"
        else:
            allowed = {"start", "display", "hardware", "buttons", "multi", "system", "device", "modules", "apps", "applications", "applications_print", "applications_room", "applications_timer", "music", "integrations", "rooms", "speakers", "printers", "ir-bridges"}
            if return_page not in allowed:
                return_page = "start"
            path = "/?" + urllib.parse.urlencode({"page": return_page})
        if return_device:
            separator = "&" if "?" in path else "?"
            path += separator + urllib.parse.urlencode({"device": return_device})
        if return_page == "integrations":
            action = getattr(self, "path", "")
            anchor = ("music-assistant" if action == "/system/music-assistant" else "ard-sounds" if action == "/system/ard-sounds" else "radio-browser" if action == "/system/radio-browser" and getattr(self,"_curnt_integration_panel","") != "audio" else
                      "raumfeld-system" if action in {"/system/presto-timer-rooms","/system/radio-browser"} else
                      "raumfeld-radio" if action == "/system/raumfeld-radio" else
                      "raumfeld-radio" if action == "/system/raumfeld-multiroom" else
                      "spotify-system" if action.startswith("/system/spotify/") else
                      "hue-system" if action.startswith("/system/hue/") else
                      "hue-room-ambient" if action.startswith("/music/hue/") else
                      "prusalink-system" if action == "/system/prusalink" else "ha-integration")
            if action == "/system/rooms": anchor = "logical-speakers"
            if getattr(self,"_curnt_integration_panel","") == "artwork": anchor = "radio-artwork"
            path += "#"+anchor
        if return_page == "speakers":
            sid=str(getattr(self,"_curnt_speaker_id",""))
            if sid and len(sid)<=128 and all(c.isascii() and (c.isalnum() or c in "_-") for c in sid):
                path += "#speaker-"+sid
            elif getattr(self,"_curnt_speaker_add",False):path += "#speaker-add"
            elif getattr(self,"path","")=="/system/raumfeld-multiroom":path += "#silk-speaker-list"
            else:path += "#logical-speakers"
        if return_page == "rooms":
            action = getattr(self, "path", "")
            if action in {"/system/hue/room", "/music/hue/room"}:path += "#hue-room-ambient"
            elif action.startswith("/system/nfc"):path += "#nfc-tags"
            elif action in {"/system/rooms","/system/presto-timer-rooms"}:
                rid=str(getattr(self,"_curnt_room_id", ""))
                part=getattr(self,"_curnt_room_part", "controls")
                if rid and len(rid)<=128 and all(c.isascii() and (c.isalnum() or c in "_-") for c in rid) and part in {"controls","music","chime"}:
                    path += "#room-"+rid+"/"+part
        # A failed Save returns to the same editor, not a successful close.
        editor = str(getattr(self, "_curnt_edit_module", ""))
        if kind == "error" and return_page == "modules" and editor and len(editor) <= 128 and all(c.isascii() and (c.isalnum() or c in "_-") for c in editor):
            path += "&" + urllib.parse.urlencode({"edit_module": editor})
        sessions = getattr(self, "_sessions", None)
        if sessions is not None:
            sessions.set_flash(self.session_id(), str(message), kind)
        self.redirect(path)

    def form(self) -> dict[str, list[str]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Ungültige Anfragegröße.") from exc
        if length < 0 or length > 12_000_000:
            raise ValueError("Ungültige Anfragegröße.")
        body = self.rfile.read(length)
        if len(body) != length:
            raise ValueError("Unvollständiger Anfragekörper.")
        return urllib.parse.parse_qs(body.decode("utf-8", errors="strict"), keep_blank_values=True)


    def multipart_form(self) -> tuple[dict[str, list[str]], dict[str, tuple[str, bytes]]]:
        """Parse a bounded multipart/form-data request without cgi (removed in Python 3.13)."""
        from email.parser import BytesParser
        from email.policy import default
        content_type = self.headers.get("Content-Type", "")
        if not content_type.lower().startswith("multipart/form-data"):
            raise ValueError("Multipart-Upload erwartet.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Ungültige Firmware-Uploadgröße.") from exc
        if length <= 0 or length > 9_000_000:
            raise ValueError("Firmware-Upload ist zu groß oder leer.")
        body = self.rfile.read(length)
        if len(body) != length:
            raise ValueError("Unvollständiger Firmware-Upload.")
        message = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
        )
        if not message.is_multipart():
            raise ValueError("Ungültiger Multipart-Upload.")
        fields: dict[str, list[str]] = {}
        files: dict[str, tuple[str, bytes]] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if not name:
                continue
            payload = part.get_payload(decode=True) or b""
            filename = part.get_filename()
            if filename is not None:
                files[str(name)] = (str(filename), payload)
            else:
                fields.setdefault(str(name), []).append(payload.decode("utf-8", errors="strict"))
        return fields, files

    def session_id(self) -> str | None:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        item = cookie.get(self._session_cookie)
        return item.value if item else None

    def session(self):
        return self._sessions.get(self.session_id())

    def require_csrf(self, form: dict[str, list[str]], session) -> None:
        supplied = self._first_value(form, "csrf_token")
        if not session or not hmac.compare_digest(supplied, session.csrf_token):
            raise PermissionError("Ungültige oder abgelaufene Formularsitzung.")
