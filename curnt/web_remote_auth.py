"""Private, revocable Web Remote credentials and sessions (not admin auth)."""
import hashlib
import hmac
import re
import secrets
import time
import threading
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware
from curnt.web_auth import hash_password, verify_password

SESSION_SECONDS = 12 * 3600
REMEMBER_SECONDS = 30 * 86400
MAX_SESSIONS = 20
_USERNAME = re.compile(r"[A-Za-z0-9_.-]{3,64}", re.ASCII)
_SESSION = re.compile(r"[A-Za-z0-9_-]{43}", re.ASCII)
_LOCK = threading.Lock()
_ATTEMPTS = {}
# Comparable work for unknown usernames.
_DUMMY = hash_password(secrets.token_urlsafe(32), iterations=600_000)


def configure(path, key, username, password):
    username = username.strip()
    if not _USERNAME.fullmatch(username):
        raise ValueError('Benutzername: 3–64 Zeichen (Buchstaben, Ziffern, Punkt, Unterstrich, Bindestrich).')
    if not 10 <= len(password) <= 256:
        raise ValueError('Passwort: 10–256 Zeichen.')
    encoded = hash_password(password, iterations=600_000)
    with badgeware.locked(path) as doc:
        item = badgeware.entries(doc).get(key)
        if not item or not item.get('web_remote'):
            raise ValueError('Web Remote erforderlich.')
        if any(k != key and v.get('web_username','').casefold() == username.casefold()
               for k,v in badgeware.entries(doc).items() if v.get('web_remote')):
            raise ValueError('Benutzername bereits vergeben.')
        doc['badgeware'][key].update(hardware='web', device_class='web', web_remote=True, web_username=username,
            web_password_hash=encoded, web_sessions={}, token=secrets.token_urlsafe(32), nfc_reader_enabled=False)
        atomic_write_json(path,doc,mode=0o600)


def revoke_all(path,key):
    with badgeware.locked(path) as doc:
        item = badgeware.entries(doc).get(key)
        if not item or not item.get('web_remote'):
            raise ValueError('Web Remote erforderlich.')
        doc['badgeware'][key]['web_sessions']={}
        atomic_write_json(path,doc,mode=0o600)


def _digest(sid):
    return hashlib.sha256(sid.encode('ascii')).hexdigest()


def _prune(sessions,now):
    return {k:v for k,v in sessions.items() if isinstance(v,dict) and v.get('expires',0)>now}


def active_count(item):
    return len(_prune(item.get('web_sessions',{}), time.time()))


def _attempt(peer):
    now=time.monotonic()
    with _LOCK:
        for k,v in list(_ATTEMPTS.items()):
            if now-v[0]>=300: _ATTEMPTS.pop(k,None)
        if len(_ATTEMPTS)>=1024 and peer not in _ATTEMPTS: return False
        start,count=_ATTEMPTS.get(peer,(now,0))
        if count>=5: return False
        _ATTEMPTS[peer]=(start,count+1)
        return True


def login(path, username, password, remember, secure, peer):
    if not _attempt(peer):
        raise BlockingIOError('Zu viele Anmeldeversuche. Bitte später erneut versuchen.')
    if not isinstance(username,str) or not isinstance(password,str) or len(password)>256 or len(username)>64:
        return None
    doc=badgeware.load(path)
    match=next(((key,item) for key,item in badgeware.entries(doc).items() if item.get('web_remote')
                and item.get('web_username','').casefold()==username.strip().casefold() and item.get('web_password_hash')),None)
    encoded=match[1]['web_password_hash'] if match else _DUMMY
    if not verify_password(password,encoded) or not match: return None
    key,_=match
    sid=secrets.token_urlsafe(32); now=int(time.time())
    ttl=REMEMBER_SECONDS if remember else SESSION_SECONDS
    with badgeware.locked(path) as doc:
        item=doc.get('badgeware',{}).get(key)
        if not item or not item.get('web_remote') or item.get('web_password_hash')!=encoded: return None
        sessions=_prune(item.get('web_sessions',{}),now)
        # Limit active browsers; drop oldest when the cap is reached.
        sessions=dict(sorted(sessions.items(),key=lambda x:x[1]['issued'])[-(MAX_SESSIONS-1):])
        sessions[_digest(sid)]={'issued':now,'expires':now+ttl,'secure':bool(secure)}
        item['web_sessions']=sessions
        atomic_write_json(path,doc,mode=0o600)
    with _LOCK: _ATTEMPTS.pop(peer,None)
    return sid,ttl


def resolve(path,sid,secure):
    if not isinstance(sid,str) or not _SESSION.fullmatch(sid): return None
    digest=_digest(sid); now=time.time()
    for key,item in badgeware.entries(badgeware.load(path)).items():
        if not item.get('web_remote') or not item.get('web_password_hash'): continue
        session=item.get('web_sessions',{}).get(digest,{})
        if session.get('expires',0)>now and session.get('secure') is bool(secure):
            return key,item
    return None


def logout(path,sid,secure):
    match=resolve(path,sid,secure)
    if not match: return
    with badgeware.locked(path) as doc:
        item=doc.get('badgeware',{}).get(match[0])
        if item and item.get('web_remote'):
            item.get('web_sessions',{}).pop(_digest(sid),None)
            atomic_write_json(path,doc,mode=0o600)
