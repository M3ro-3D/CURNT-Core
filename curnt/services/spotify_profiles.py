"""Master-owned account slots. Device tokens never select an account via request data."""
from pathlib import Path
import hashlib, json, threading, time
from curnt.services import spotify_direct as direct

DEFAULT='default'
SECOND='second'
SLOTS=(DEFAULT,SECOND)

def slot(value):
    if value not in SLOTS: raise ValueError('Invalid Spotify profile')
    return value

def token_path(account=DEFAULT, private_dir=None):
    slot(account)
    if private_dir is None and account==DEFAULT:return direct.TOKEN_PATH
    base=Path(private_dir or direct.PRIVATE_DIR)
    return (base if account==DEFAULT else base/'spotify-accounts'/SECOND)/'spotify_direct_tokens.json'

def account(config):
    return slot(config.get('spotify_profile',DEFAULT))

def path_for(config):
    return token_path(account(config))

def verify(config):
    if config.get('provider')=='spotify_direct' and '_spotify_authorization_id' in config and direct.credentials(path_for(config)).get('authorization_id')!=config['_spotify_authorization_id']:
        raise RuntimeError('Spotify authorization changed; reconnect')

def scope(config):
    provider=config.get('provider','home_assistant')
    if provider=='spotify_direct':
        verify(config)
        path=path_for(config)
        identity=[provider,account(config),direct.credentials(path).get('authorization_id')]
    else: identity=[provider,config.get('entity_id','')]
    return hashlib.sha256(json.dumps(identity,separators=(',',':')).encode()).hexdigest()

def configured(account_id, private_dir=None):
    return bool(direct.authorized_client_id(token_path(account_id,private_dir)))

def display_label(account_id,private_dir=None,language='de'):
    doc=direct.credentials(token_path(account_id,private_dir))
    profile=doc.get('spotify_identity') or {}
    name=profile.get('display_name') or profile.get('id')
    if isinstance(name,str) and name.strip():
        other=direct.credentials(token_path(SECOND if account_id==DEFAULT else DEFAULT,private_dir)).get('spotify_identity') or {}
        if name==(other.get('display_name') or other.get('id')):
            return name+' · '+('1' if account_id==DEFAULT else '2')
        return name
    return ('Account 1' if account_id==DEFAULT else 'Account 2') if language=='en' else ('Konto 1' if account_id==DEFAULT else 'Konto 2')

_lock=threading.RLock()
_sources={}

def sample(private_dir):
    """One coalesced, demand-driven sample for the second account. No idle worker."""
    from curnt.services import spotify_runtime as runtime
    base=Path(private_dir)
    if base==direct.PRIVATE_DIR: return
    auth=direct.credentials(base/'spotify_direct_tokens.json')
    ident=auth.get('authorization_id')
    if not ident or not auth.get('refresh_token'): raise RuntimeError('Spotify profile not authorized')
    with _lock:
        now=time.monotonic()
        entry=_sources.get(base)
        if entry is None or entry['auth']!=ident:
            inspection=runtime.runtime_dir(base)/'spotify_developer.json'
            entry={'source':runtime.SpotifyStateSource(base,inspection_path=inspection),'auth':ident,'due':0,'marker':None,'reason':'waiting','last':0}
            _sources[base]=entry
        from curnt.atomic_io import atomic_write_json
        pacing=runtime.runtime_dir(base)/'secondary_pacing.json'
        with direct.token_lock(pacing):
            try: shared=json.loads(pacing.read_text())
            except (OSError,ValueError):shared={}
            if shared.get('auth')!=ident:shared={}
            if shared:
                entry.update(due=shared['due'],last=shared['last'],marker=shared.get('marker'),reason=shared.get('reason'))
            marker=runtime.playback_request(base,ident)
            # Same monotonic clock across local master/web processes. Coalesce
            # while allowing a user command to interrupt only normal polling.
            changed=marker and marker!=entry['marker'] and entry['reason']=='ok' and now-entry['last']>=1
            if now>=entry['due'] or changed:
                wait=entry['source'].poll_once()
                entry.update(due=time.monotonic()+max(.5,wait),last=time.monotonic(),marker=marker,reason=runtime.read_snapshot(base).get('reason'))
                atomic_write_json(pacing,{k:entry[k] for k in ('auth','due','last','marker','reason')},mode=0o600)
