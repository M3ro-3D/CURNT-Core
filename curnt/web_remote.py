"""Web Remote boundary: private LAN HTTP or existing HTTPS, never raw device API on HTTP."""
from pathlib import Path
from email.message import Message
from http.cookies import SimpleCookie
import ipaddress
import json
import ssl
import socket
from urllib.parse import urlsplit

ASSETS = {'/remote': ('remote.html', 'text/html; charset=utf-8'),
          '/remote/': ('remote.html', 'text/html; charset=utf-8'),
          '/remote.js': ('remote.js', 'application/javascript; charset=utf-8'),
          '/remote.css': ('remote.css', 'text/css; charset=utf-8'),
          '/remote/orbit.css': ('remote_orbit.css', 'text/css; charset=utf-8'),
          '/remote/orbit.js': ('remote_orbit.js', 'application/javascript; charset=utf-8'),
          '/remote/room.js': ('remote_room.js', 'application/javascript; charset=utf-8'),
          '/remote/room.css': ('remote_room.css', 'text/css; charset=utf-8'),
          '/remote/favicon.png': ('favicon.png','image/png'),
          '/remote/manifest.webmanifest': ('remote.webmanifest','application/manifest+json'),
          '/remote/icon-192.png': ('remote-icon-192.png','image/png'),
          '/remote/icon-512.png': ('remote-icon-512.png','image/png')}
FONTS = {f'/remote/fonts/Sora-{weight}.ttf': (f'Sora-{weight}.ttf','font/ttf')
         for weight in ('Regular','Medium','SemiBold','Bold','ExtraBold')}
ASSETS['/remote/rack-font.ttf'] = ('RackMono.ttf','font/ttf')
ASSETS['/remote/orbit-font.ttf'] = ('OrbitCondensed-Bold.ttf','font/ttf')
ASSETS.update(FONTS)
GET = frozenset('/remote/api/'+p for p in (
    'presto/settings','music/state','music/media','music/cover','room/state','room/rooms','room/entity',
    'av/state','timer/state','print/state','print/printers','print/image'))
POST = frozenset('/remote/api/'+p for p in ('av/command','music/command','room/command','timer/command'))
AUTH = frozenset(('/remote/login','/remote/logout','/remote/session'))
NETWORKS = tuple(ipaddress.ip_network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8','169.254.0.0/16','::1/128','fc00::/7','fe80::/10'))


def local_ip(value):
    try:
        addr=ipaddress.ip_address(value.split('%')[0])
        if isinstance(addr,ipaddress.IPv6Address) and addr.ipv4_mapped: addr=addr.ipv4_mapped
        return any(addr in net for net in NETWORKS)
    except (ValueError,AttributeError): return False


def secure(h):
    return isinstance(h.connection, ssl.SSLSocket)


def local_request(h):
    if not local_ip(h.client_address[0]): return False
    host=h.headers.get('Host','')
    try:
        parsed=urlsplit('http://'+host)
        name=(parsed.hostname or '').lower().rstrip('.')
        if not name or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment: return False
        # Public names are allowed over TLS only. HTTP restricts DNS-rebinding hosts.
        return secure(h) or local_ip(name) or name in ('localhost', socket.gethostname().lower()) or name.endswith('.local')
    except ValueError: return False


def same_origin(h,method):
    if h.headers.get('X-CURNT-Web')!='1': return False
    if h.headers.get('Sec-Fetch-Site') not in (None,'same-origin'): return False
    origin=h.headers.get('Origin')
    expected=('https://' if secure(h) else 'http://')+h.headers.get('Host','')
    return origin==expected if method=='POST' else (not origin or origin==expected)


def cookie_name(h):
    return 'CURNT_WEB_TLS' if secure(h) else 'CURNT_WEB'


def session_id(h):
    try:
        c=SimpleCookie(); c.load(h.headers.get('Cookie',''))
        return c[cookie_name(h)].value if cookie_name(h) in c else ''
    except Exception: return ''


def cookie(h,sid,ttl=None):
    value=f'{cookie_name(h)}={sid}; Path=/remote; HttpOnly; SameSite=Strict'
    if secure(h): value+='; Secure'
    if ttl is not None: value+=f'; Max-Age={ttl}'
    return value


def reply(h,data,status=200,session_cookie=None):
    raw=json.dumps(data,ensure_ascii=False).encode()
    h.send_response(status)
    h.send_header('Content-Type','application/json; charset=utf-8')
    h.send_header('Content-Length',str(len(raw)))
    h.send_header('Cache-Control','no-store')
    h.send_header('X-Content-Type-Options','nosniff')
    if session_cookie is not None: h.send_header('Set-Cookie',session_cookie)
    h.end_headers()
    try: h.wfile.write(raw)
    except (BrokenPipeError,ConnectionResetError): pass


def serve(handler):
    path = urlsplit(handler.path).path
    if path not in ASSETS: return False
    filename, content_type = ASSETS[path]
    asset = Path(__file__).resolve().parents[1] / 'assets' / ('fonts' if path in FONTS else 'web') / filename
    if not asset.is_file():
        reply(handler,{'error':'not_found'},404); return True
    data = asset.read_bytes()
    if filename == 'remote.html':
        from curnt.web_login_style import css, remote_panel
        from curnt.version import VERSION
        data = (data.decode('utf-8').replace('<!-- CURNT_LOGIN_STYLE -->','<style>'+css(remote=True)+'</style>')
                .replace('<!-- CURNT_LOGIN_PANEL -->',remote_panel())
                .replace('<!-- CURNT_REMOTE_VERSION -->',VERSION)).encode('utf-8')
    handler.send_response(200)
    handler.send_header('Content-Type', content_type)
    handler.send_header('Content-Length', str(len(data)))
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('X-Content-Type-Options', 'nosniff')
    handler.send_header('X-Frame-Options', 'DENY')
    handler.send_header('Referrer-Policy', 'no-referrer')
    handler.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; manifest-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    handler.end_headers()
    try: handler.wfile.write(data)
    except (BrokenPipeError, ConnectionResetError): pass
    return True


def dispatch(h, method, config_path, role, forward):
    url=urlsplit(h.path); path=url.path
    if path not in ASSETS and not path.startswith('/remote/'): return False
    if not local_request(h) or role not in ('active','standalone'):
        h.close_connection=True; reply(h,{'error':'Nur im lokalen Netz am Master verfügbar.'},403); return True
    if method=='GET' and path in ASSETS: return serve(h)
    if not ((method=='GET' and path in GET|{'/remote/session'}) or
            (method=='POST' and path in POST|{'/remote/login','/remote/logout'})):
        h.close_connection=True; reply(h,{'error':'not_found'},404); return True
    if not same_origin(h,method):
        h.close_connection=True; reply(h,{'error':'invalid_origin'},403); return True
    from curnt import web_remote_auth as auth
    registry=config_path.parent/'tufty_music.json'
    if path=='/remote/login':
        try:
            n=int(h.headers.get('Content-Length','0'))
            if not 0<n<=4096 or h.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError()
            data=json.loads(h.rfile.read(n))
            if not isinstance(data,dict): raise ValueError()
            remember=data.get('remember') is True
            result=auth.login(registry,data.get('username'),data.get('password'),remember,secure(h),h.client_address[0])
        except BlockingIOError:
            reply(h,{'error':'Zu viele Anmeldeversuche. Bitte später erneut versuchen.'},429); return True
        except (ValueError,TypeError):
            h.close_connection=True; reply(h,{'error':'Ungültige Anmeldung.'},400); return True
        if not result: reply(h,{'error':'Benutzername oder Passwort falsch.'},401); return True
        sid,ttl=result
        # Replace any previous browser session (cookie is never returned in JSON).
        auth.logout(registry,session_id(h),secure(h))
        reply(h,{'ok':True},session_cookie=cookie(h,sid,ttl if remember else None)); return True
    sid=session_id(h)
    if path=='/remote/logout':
        auth.logout(registry,sid,secure(h))
        h.close_connection=True; reply(h,{'ok':True},session_cookie=cookie(h,'',0)); return True
    match=auth.resolve(registry,sid,secure(h))
    if not match:
        h.close_connection=True; reply(h,{'error':'Anmeldung erforderlich.'},401,session_cookie=cookie(h,'',0)); return True
    if path=='/remote/session':
        reply(h,{'ok':True}); return True
    # Forward only the explicit remote routes and selected headers. The bearer
    # never leaves the server; normal device service authorization still runs.
    old_path,old_headers=h.path,h.headers
    attrs=Message()
    for name in ('Content-Length','Content-Type','X-CURNT-Room'):
        if old_headers.get(name) is not None: attrs[name]=old_headers[name]
    attrs['Authorization']='Bearer '+match[1]['token']
    attrs['X-CURNT-Android']='1'
    h.headers=attrs
    h.path='/api/tufty/'+path.removeprefix('/remote/api/')+('?' + url.query if url.query else '')
    try: forward()
    finally: h.path,h.headers=old_path,old_headers
    return True


def direct_web_bearer(h,config_path):
    header=h.headers.get('Authorization','')
    if not header.startswith('Bearer '): return False
    from curnt.services import badgeware
    import hmac
    return any(item.get('web_remote') and hmac.compare_digest(header.encode('utf-8'),('Bearer '+item['token']).encode('utf-8'))
               for item in badgeware.entries(badgeware.load(config_path.parent/'tufty_music.json')).values())
