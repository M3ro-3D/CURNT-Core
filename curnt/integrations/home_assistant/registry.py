from __future__ import annotations

import json
import urllib.parse
from typing import Any

import websocket


def _ws_url(base_url: str) -> str:
    parsed = urllib.parse.urlparse(str(base_url or '').strip().rstrip('/'))
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc:
        raise ValueError('Ungültige Home-Assistant-Adresse.')
    scheme = 'wss' if parsed.scheme == 'https' else 'ws'
    path = (parsed.path.rstrip('/') if parsed.path else '') + '/api/websocket'
    return urllib.parse.urlunparse((scheme, parsed.netloc, path, '', '', ''))


def _recv_json(ws: Any) -> dict[str, Any]:
    payload = json.loads(ws.recv())
    if not isinstance(payload, dict):
        raise RuntimeError('Home Assistant lieferte eine ungültige WebSocket-Antwort.')
    return payload


def fetch_registry_context(base_url: str, token: str, *, timeout: float = 12.0) -> dict[str, dict[str, Any]]:
    """Return UI-safe entity/device registry context keyed by entity_id.

    The current HA display registry API is intentionally used instead of trying
    to infer device membership from entity IDs. Serial numbers/identifiers are
    neither requested nor persisted by CURNT.
    """
    ws = websocket.create_connection(_ws_url(base_url), timeout=timeout)
    try:
        hello = _recv_json(ws)
        if hello.get('type') != 'auth_required':
            raise RuntimeError('Home Assistant erwartete keine Authentifizierung.')
        ws.send(json.dumps({'type': 'auth', 'access_token': str(token)}))
        auth = _recv_json(ws)
        if auth.get('type') != 'auth_ok':
            raise RuntimeError('Home Assistant hat den Token für die Registry-Abfrage abgelehnt.')

        ws.send(json.dumps({'id': 1, 'type': 'config/entity_registry/list_for_display'}))
        ws.send(json.dumps({'id': 2, 'type': 'config/device_registry/list'}))
        ws.send(json.dumps({'id': 3, 'type': 'config/area_registry/list'}))
        replies: dict[int, dict[str, Any]] = {}
        while len(replies) < 3:
            message = _recv_json(ws)
            message_id = message.get('id')
            if isinstance(message_id, int) and message_id in {1, 2, 3}:
                replies[message_id] = message
        if not replies[1].get('success') or not replies[2].get('success'):
            raise RuntimeError('Home Assistant konnte Entity-/Device-Registry nicht liefern.')

        entity_result = replies[1].get('result') or {}
        entity_rows = entity_result.get('entities', []) if isinstance(entity_result, dict) else []
        device_rows = replies[2].get('result') or []
        devices = {
            str(item.get('id', '')): item
            for item in device_rows
            if isinstance(item, dict) and str(item.get('id', '')).strip()
        }

        def root_device_id(device_id: str) -> str:
            current = str(device_id or '')
            seen: set[str] = set()
            while current and current not in seen:
                seen.add(current)
                row = devices.get(current) or {}
                parent = str(row.get('via_device_id') or row.get('via_device') or '')
                if not parent or parent not in devices:
                    break
                current = parent
            return current or str(device_id or '')

        areas = {str(a.get('area_id')): str(a.get('name') or a.get('area_id')) for a in (replies[3].get('result') or []) if isinstance(a, dict)} if replies[3].get('success') else {}
        context: dict[str, dict[str, Any]] = {}
        for row in entity_rows:
            if not isinstance(row, dict):
                continue
            entity_id = str(row.get('ei') or '').strip()
            if not entity_id:
                continue
            device_id = str(row.get('di') or '').strip()
            root_id = root_device_id(device_id) if device_id else ''
            device = devices.get(device_id, {}) if device_id else {}
            root = devices.get(root_id, {}) if root_id else {}
            device_name = str(device.get('name_by_user') or device.get('name') or device.get('default_name') or '').strip()
            root_name = str(root.get('name_by_user') or root.get('name') or root.get('default_name') or device_name).strip()
            context[entity_id] = {
                'integration': str(row.get('pl') or '').strip(),
                'device_id': device_id,
                'root_device_id': root_id,
                'entity_name': str(row.get('en') or '').strip(),
                'area_id': str(row.get('ai') or device.get('area_id') or '').strip(),
                'area_name': areas.get(str(row.get('ai') or device.get('area_id') or '').strip(), ''),
                'device_name': device_name,
                'root_device_name': root_name,
                'manufacturer': str(device.get('manufacturer') or device.get('default_manufacturer') or root.get('manufacturer') or root.get('default_manufacturer') or '').strip(),
                'model': str(device.get('model') or device.get('default_model') or root.get('model') or root.get('default_model') or '').strip(),
            }
        return context
    finally:
        try:
            ws.close()
        except Exception:
            pass


def enrich_states(states: list[dict[str, Any]], context: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for raw in states:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        entity_id = str(item.get('entity_id', ''))
        metadata = context.get(entity_id)
        if metadata:
            item['_curnt'] = dict(metadata)
        enriched.append(item)
    return enriched


def fetch_area_registry(base_url: str, token: str, *, timeout: float = 6.0) -> dict[str, str]:
    """Query HA Areas independently from entity/device membership.

    Called on explicit ROOM CONTROL editor refresh, never on a page render.
    """
    ws = websocket.create_connection(_ws_url(base_url), timeout=timeout)
    try:
        if _recv_json(ws).get('type') != 'auth_required':
            raise RuntimeError('Home Assistant WebSocket authentication unavailable')
        ws.send(json.dumps({'type': 'auth', 'access_token': str(token)}))
        if _recv_json(ws).get('type') != 'auth_ok':
            raise RuntimeError('Home Assistant rejected registry credentials')
        ws.send(json.dumps({'id': 1, 'type': 'config/area_registry/list'}))
        # HA can deliver unrelated events while waiting for the area response.
        for _ in range(25):
            reply = _recv_json(ws)
            if reply.get('id') != 1:
                continue
            if not reply.get('success') or not isinstance(reply.get('result'), list):
                raise RuntimeError('Home Assistant area registry unavailable')
            result = {}
            for item in reply['result']:
                if not isinstance(item, dict):
                    continue
                area_id = str(item.get('area_id') or '').strip()
                name = str(item.get('name') or '').strip()
                if area_id and name and len(area_id) <= 128 and len(name) <= 128:
                    result[area_id] = name
            return result
        raise RuntimeError('Home Assistant area registry response timed out')
    finally:
        try:
            ws.close()
        except Exception:
            pass
