"""Small, bounded LAN-only UPnP renderer for CURNT timer chimes.

The timer owns alarm state. This transport only starts/stops an MP3 URL; it
never attempts to emulate a Raumfeld controller or to manage Spotify queues.
SSDP discovery is explicit, not run during page rendering or normal polling.
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path
from contextlib import closing

SERVICE = 'urn:schemas-upnp-org:service:AVTransport:1'
MP3 = Path(__file__).resolve().parents[1] / 'media' / 'timer_gong.mp3'
MAX_DESCRIPTION = 128 * 1024
MAX_SOAP = 64 * 1024


def _lan_ip(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError as exc:
        raise ValueError('Raumfeld: nur lokale IPv4-Adressen verwenden') from exc
    if ip.version != 4 or not (ip.is_private and not ip.is_loopback and not ip.is_link_local and not ip.is_multicast and not ip.is_unspecified and not ip.is_reserved):
        raise ValueError('Raumfeld-Gerät muss im privaten LAN liegen')
    return str(ip)


def validate_location(value):
    value = str(value or '').strip()
    if not value:
        return ''
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != 'http' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError('Ungültige UPnP-Geräteadresse')
    _lan_ip(parsed.hostname)
    if parsed.port is None or not 1 <= parsed.port <= 65535 or len(value) > 300:
        raise ValueError('Raumfeld: ungültiger Geräte-Port')
    return value


def _safe_open(url, *, data=None, headers=None, timeout=3):
    # No redirects or proxies; both are needed to keep an admin-selected LAN
    # device from redirecting privileged requests to external/internal services.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError('UPnP-Weiterleitung nicht erlaubt')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, data=data, headers=headers or {},
                                     method='POST' if data is not None else 'GET')
    with opener.open(request, timeout=timeout) as response:
        return response.read(MAX_DESCRIPTION + 1 if data is None else MAX_SOAP + 1)


def renderer(location):
    location = validate_location(location)
    if not location:
        raise ValueError('Kein Raumfeld-Gerät ausgewählt')
    raw = _safe_open(location)
    if len(raw) > MAX_DESCRIPTION:
        raise ValueError('Raumfeld-Gerätebeschreibung zu groß')
    root = ET.fromstring(raw)
    # Refuse to control a different speaker that has inherited a known address.
    from curnt.services.silk_discovery import read
    import os
    private=Path(os.environ.get('CURNT_PRIVATE_CONFIG','/opt/curnt/private/config.toml')).parent
    expected=read(private).get('audio_identity',{}).get(location)
    if expected:
        identities={(d.findtext('{*}UDN') or '').strip().casefold() for d in root.iter() if d.tag.rsplit('}',1)[-1]=='device' and any((v.text or '').startswith('urn:schemas-upnp-org:service:AVTransport:') for v in d.findall('./{*}serviceList/{*}service/{*}serviceType'))}
        if identities!={expected.casefold()}:raise ValueError('Raumfeld: Lautsprecheridentität nicht eindeutig – Zuordnung prüfen')
    for service in root.iter():
        if service.tag.rsplit('}', 1)[-1] != 'service':
            continue
        fields = {child.tag.rsplit('}',1)[-1]: (child.text or '').strip() for child in service}
        kind = fields.get('serviceType', '')
        if kind.startswith('urn:schemas-upnp-org:service:AVTransport:'):
            control = urllib.parse.urljoin(location, fields.get('controlURL',''))
            address = urllib.parse.urlsplit(control)
            source = urllib.parse.urlsplit(location)
            if (address.scheme != 'http' or address.hostname != source.hostname or address.port != source.port
                    or address.username or address.password):
                raise ValueError('UPnP-Steueradresse außerhalb des Lautsprechers')
            return control, kind
    raise ValueError('Gerät bietet keinen AVTransport-Dienst')


def soap(control, service, action, params=()):
    body = ''.join('<'+k+'>'+escape(str(v), quote=True)+'</'+k+'>' for k,v in params)
    xml = ('<?xml version="1.0" encoding="utf-8"?>'
           '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
           '<s:Body><u:'+action+' xmlns:u="'+escape(service, quote=True)+'">'
           +body+'</u:'+action+'></s:Body></s:Envelope>')
    raw = _safe_open(control, data=xml.encode('utf-8'),
                     headers={'Content-Type':'text/xml; charset="utf-8"', 'SOAPAction':'"'+service+'#'+action+'"'})
    if len(raw) > MAX_SOAP:
        raise ValueError('Raumfeld-Antwort zu groß')
    root = ET.fromstring(raw)
    if any(tag.tag.rsplit('}',1)[-1]=='Fault' for tag in root.iter()):
        raise RuntimeError('Raumfeld hat den Wiedergabebefehl abgelehnt')
    return {el.tag.rsplit('}',1)[-1]: (el.text or '') for el in root.iter()}


def current_uri(location):
    control, service = renderer(location)
    result = soap(control, service, 'GetMediaInfo', (('InstanceID', 0),))
    return result.get('CurrentURI', '')


def play(location, url):
    control, service = renderer(location)
    # DIDL metadata is optional in UPnP AVTransport, but supplying the MIME
    # type helps older Raumfeld renderers accept an otherwise unknown MP3 URL.
    didl = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            '<item id="curnt-timer" parentID="0" restricted="1">'
            '<dc:title>CURNT TIMER</dc:title>'
            '<upnp:class>object.item.audioItem.musicTrack</upnp:class>'
            '<res protocolInfo="http-get:*:audio/mpeg:*">'
            + escape(url, quote=True) + '</res></item></DIDL-Lite>')
    soap(control, service, 'SetAVTransportURI', (
        ('InstanceID', 0), ('CurrentURI', url), ('CurrentURIMetaData', didl)))
    soap(control, service, 'Play', (('InstanceID', 0), ('Speed', '1')))


def stop_if_ours(location, url):
    """Never interrupt a later user-selected source."""
    control, service = renderer(location)
    info = soap(control, service, 'GetMediaInfo', (('InstanceID',0),))
    if info.get('CurrentURI') != url:
        return False
    soap(control, service, 'Stop', (('InstanceID',0),))
    return True



def playback_state(location, expected_url):
    """Read the speaker, without confusing a changed source with a finished MP3.

    Returned values: playing, stopped, paused, buffering, changed. Callers
    should treat request/UPnP errors as unknown, not as successful completion.
    """
    control, service = renderer(location)
    info = soap(control, service, 'GetMediaInfo', (('InstanceID', 0),))
    current = info.get('CurrentURI', '')
    state = soap(control, service, 'GetTransportInfo', (('InstanceID', 0),)).get('CurrentTransportState', '').upper()
    if current and current != expected_url:
        return 'changed'
    if not current and state not in ('STOPPED', 'NO_MEDIA_PRESENT'):
        return 'changed'
    if state == 'PLAYING':
        return 'playing'
    if state in ('STOPPED', 'NO_MEDIA_PRESENT'):
        return 'stopped'
    if state in ('PAUSED_PLAYBACK', 'PAUSED_RECORDING'):
        return 'paused'
    return 'buffering'


def mp3_duration_seconds(data):
    """Duration from MPEG Layer III frames (CBR *and* VBR), no ffmpeg needed.

    An unrecognised/malformed MP3 returns None. Never infer a short runtime
    from its byte count: a 128 KiB user upload could be a long low-rate MP3.
    """
    if not isinstance(data, bytes) or not data:
        return None
    offset = 0
    if data.startswith(b'ID3') and len(data) >= 10:
        sizes = data[6:10]
        if any(byte & 0x80 for byte in sizes):
            return None
        offset = 10 + sum(byte << shift for byte,shift in zip(sizes,(21,14,7,0)))
        if data[5] & 0x10:  # ID3v2 footer
            offset += 10
    rates = {3: (44100,48000,32000), 2:(22050,24000,16000), 0:(11025,12000,8000)}
    mpeg1 = (0,32,40,48,56,64,80,96,112,128,160,192,224,256,320)
    mpeg2 = (0,8,16,24,32,40,48,56,64,80,96,112,128,144,160)
    seconds, frames = 0.0, 0
    end = len(data)
    while offset + 4 <= end:
        if data[offset:offset+3] == b'TAG' and end - offset <= 128:
            break  # optional ID3v1 footer
        header = int.from_bytes(data[offset:offset+4], 'big')
        version, layer = (header >> 19) & 3, (header >> 17) & 3
        bitrate_index, rate_index = (header >> 12) & 15, (header >> 10) & 3
        if ((header >> 21) != 0x7ff or version == 1 or layer != 1
                or bitrate_index in (0,15) or rate_index == 3):
            if frames:
                return None  # interior junk means we cannot trust duration
            offset += 1
            continue
        rate = rates[version][rate_index]
        bitrate = (mpeg1 if version == 3 else mpeg2)[bitrate_index]
        frame_size = ((144 if version == 3 else 72) * bitrate * 1000 // rate) + ((header >> 9) & 1)
        if offset + frame_size > end:
            return None
        seconds += (1152 if version == 3 else 576) / rate
        frames += 1
        offset += frame_size
    return seconds if frames >= 2 else None


def master_url_for(location, run_id, secret, *, port=8080):
    """Determine reachable Master source IP via the actual route to speaker."""
    host = _lan_ip(urllib.parse.urlsplit(validate_location(location)).hostname)
    with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        sock.connect((host, 9))  # UDP connect sends no packets.
        local = _lan_ip(sock.getsockname()[0])
    return 'http://%s:%d/api/tufty/timer/chime/%s/%s.mp3' % (local, int(port), run_id, secret)



def cached_speakers(private_dir):
    """Stored, master-global discovery results; no network access during UI rendering."""
    import json
    try:
        data = json.loads((Path(private_dir) / 'tufty_raumfeld_speakers.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    result = []
    if not isinstance(data, list):
        return result
    for item in data[:64]:
        if not isinstance(item, dict):
            continue
        try:
            url = validate_location(item.get('location', ''))
        except (ValueError, TypeError):
            continue
        name = str(item.get('name') or url).strip()[:100]
        if url and name:
            result.append({'name': name, 'location': url})
    return result


def save_speakers(private_dir, speakers):
    """Store successful discovery once for all Tufty timers across sessions."""
    import json
    import os
    private = Path(private_dir)
    private.mkdir(parents=True, exist_ok=True)
    normalized = []
    for item in speakers[:64]:
        url = validate_location(item['location'])
        if url:
            normalized.append({'name': str(item.get('name') or url).strip()[:100], 'location': url})
    target = private / 'tufty_raumfeld_speakers.json'
    tmp = target.with_name(target.name + '.tmp.' + str(os.getpid()))
    try:
        tmp.write_text(json.dumps(normalized, ensure_ascii=False), encoding='utf-8')
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return normalized

def discover(*, timeout=1.8):
    """Opt-in SSDP scan with bounded size/time; only same-subnet addresses.

    Tests and actual hardware remain necessary; receivers may advertise zone
    coordinator/virtual renderer rather than individual physical speakers.
    """
    query = ('M-SEARCH * HTTP/1.1\r\nHOST:239.255.255.250:1900\r\n'
             'MAN:"ssdp:discover"\r\nMX:1\r\n'
             'ST:urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n').encode('ascii')
    locations = set()
    with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)) as sock:
        sock.settimeout(0.18)
        sock.sendto(query, ('239.255.255.250',1900))
        from time import monotonic
        stop = monotonic() + timeout
        while monotonic() < stop and len(locations) < 20:
            try:
                payload, address = sock.recvfrom(8192)
            except socket.timeout:
                continue
            try:
                _lan_ip(address[0]); head = payload.decode('latin-1')
                lines = [ln.partition(':') for ln in head.split('\r\n') if ':' in ln]
                location = next((v.strip() for k,_,v in lines if k.lower() == 'location'), '')
                validated = validate_location(location)
                if urllib.parse.urlsplit(validated).hostname == address[0]:
                    locations.add(validated)
            except (ValueError, TypeError):
                continue
    out = []
    for location in sorted(locations):
        try:
            raw = _safe_open(location, timeout=1.2)
            if len(raw) > MAX_DESCRIPTION: continue
            root = ET.fromstring(raw)
            values = {el.tag.rsplit('}',1)[-1]: (el.text or '') for el in root.iter()
                      if el.tag.rsplit('}',1)[-1] in ('friendlyName','manufacturer')}
            # Only Raumfeld/Teufel speakers: don't commandeer unrelated DLNA devices.
            if not any(word in (values.get('manufacturer','') + ' ' + values.get('friendlyName','')).lower()
                       for word in ('raumfeld','teufel')):
                continue
            renderer(location)  # ensure AVTransport exposed
            out.append({'name':values.get('friendlyName') or location, 'location':location})
        except (OSError, ValueError, ET.ParseError):
            continue
    return out


def serve_chime(handler, config_path, *, head_only=False):
    """Send a run-scoped MP3 (optional HTTP HEAD / single-range GET)."""
    import re
    path = urllib.parse.urlsplit(handler.path).path
    match = re.fullmatch(r'/api/tufty/timer/chime/([a-f0-9]{32})/([a-f0-9]{48})\.mp3', path)
    if not match:
        handler.send_error(404)
        return
    from curnt.services.tufty_timer import audio_bytes
    content = audio_bytes(config_path, *match.groups())
    if content is None:
        handler.send_error(404)
        return
    total = len(content)
    low, high = 0, total-1
    range_header = handler.headers.get('Range', '')
    if range_header:
        match_range = re.fullmatch(r'bytes=(\d+)-(\d*)',range_header.strip())
        if not match_range:
            handler.send_error(416)
            return
        low = int(match_range.group(1))
        high = min(total-1,int(match_range.group(2))) if match_range.group(2) else total-1
        if low > high or low >= total:
            handler.send_error(416)
            return
    fragment = content[low:high+1]
    handler.send_response(206 if range_header else 200)
    handler.send_header('Content-Type','audio/mpeg')
    handler.send_header('Content-Length',str(len(fragment)))
    handler.send_header('Accept-Ranges','bytes')
    handler.send_header('Cache-Control','no-store')
    handler.send_header('X-Content-Type-Options','nosniff')
    if range_header:
        handler.send_header('Content-Range','bytes %d-%d/%d'%(low,high,total))
    handler.end_headers()
    if not head_only:
        try:handler.wfile.write(fragment)
        except (BrokenPipeError, ConnectionResetError):pass
