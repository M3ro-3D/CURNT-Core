"""Experimental optional Alexa integration. No worker or cloud requests on import/render."""
import hashlib, json, os, subprocess, tempfile, time, threading
from pathlib import Path
from html import escape
from urllib.parse import urlsplit
from curnt.atomic_io import atomic_write_json

PYTHON=Path('/opt/curnt-alexa/venv/bin/python')
ROOT=Path(__file__).resolve().parents[2]
LOCK=threading.RLock()
POLL_LOCK=threading.Lock()
POLL_RUNNING=set()
POLL_LAST={}
PENDING={}
STATE_INTERVAL=20
DISCOVERY_INTERVAL=600
DOMAINS=('amazon.de','amazon.com','amazon.co.uk','amazon.fr','amazon.it','amazon.es','amazon.ca','amazon.com.au','amazon.co.jp')

def read(path,name):
    try:
        value=json.loads((Path(path)/('alexa_'+name+'.json')).read_text());return value if isinstance(value,dict) else {}
    except (OSError,ValueError):return {}

def write(path,name,data):atomic_write_json(Path(path)/('alexa_'+name+'.json'),data,mode=0o600)
def remove(path,name): (Path(path)/('alexa_'+name+'.json')).unlink(missing_ok=True)
def installed():return PYTHON.is_file()
def enabled(path):return read(path,'account').get('enabled') is True

def status(path):
    if not enabled(path):return 'disabled'
    if not installed():return 'dependency'
    inv=read(path,'inventory');state=inv.get('status','pending')
    return 'stale' if state=='ok' and time.time()-inv.get('at',0)>900 else state

def players(path):
    if not enabled(path):return []
    inv=read(path,'inventory'); fresh=inv.get('status')=='ok' and time.time()-inv.get('at',0)<900 and installed()
    return [dict(r,available=bool(fresh and r.get('available') and (isinstance(r.get('parent_clusters'),list) or not r.get('grouped')))) for r in inv.get('players',[]) if isinstance(r,dict) and isinstance(r.get('id'),str)]

def secure_setup(handler):
    # Admin HTTP is not TLS. Only direct loopback / SSH forwarding is allowed.
    try:return handler.client_address[0] in ('127.0.0.1','::1') and urlsplit('//'+handler.headers.get('Host','')).hostname in ('localhost','127.0.0.1','::1')
    except (ValueError,TypeError):return False

def run(path,req):
    if not installed():raise ValueError('AlexaPy fehlt – optionale Installation erforderlich.')
    with tempfile.TemporaryDirectory(prefix='alexa-',dir=path) as scratch:
        try:
            p=subprocess.run([str(PYTHON),'-m','curnt.services.alexa_worker'],cwd=ROOT,input=json.dumps({**req,'scratch':scratch}),text=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,check=True,env={**os.environ,'PYTHONPATH':str(ROOT)})
            result=json.loads(p.stdout)
        except (OSError,ValueError,subprocess.SubprocessError):raise ValueError('Alexa-Anfrage fehlgeschlagen.') from None
    if not result.get('ok'):
        errors={'auth':'Erneute Alexa-Anmeldung erforderlich.','active_group':'Alexa: aktive Lautsprechergruppe; Einzelraumsteuerung nicht bestätigt.','group_unknown':'Alexa-Gruppenstatus nicht bestätigt.','state_unknown':'Alexa-Wiedergabestatus nicht bestätigt.','target_unavailable':'Alexa-Lautsprecher nicht verfügbar.'}
        raise ValueError(errors.get(result.get('error'),'Alexa-Anfrage fehlgeschlagen.'))
    return result

def owner(session):return hashlib.sha256(str(session).encode()).hexdigest()

def start(path,session,domain,email):
    if not session or domain not in DOMAINS or not 3<=len(email)<=254 or any(ord(c)<32 for c in email):raise ValueError('Amazon-Konto oder Land ungültig.')
    with LOCK:
        result=run(path,{'op':'start','domain':domain})
        PENDING[str(Path(path).resolve())]={'owner':owner(session),'at':time.time(),'flow':result['flow'],'domain':domain,'email':email}
        return result['url']

def pending(path,session):
    p=PENDING.get(str(Path(path).resolve()),{})
    return p if session and p.get('owner')==owner(session) and 0<=time.time()-p.get('at',0)<600 else {}

def finish(path,session,redirect):
    if len(redirect)>8192:raise ValueError('Rückleitungsadresse ungültig.')
    with LOCK:
        p=pending(path,session)
        if not p:raise ValueError('Anmeldung abgelaufen. Bitte erneut beginnen.')
        PENDING.pop(str(Path(path).resolve()),None)
        result=run(path,{'op':'finish','flow':p['flow'],'domain':p['domain'],'email':p['email'],'redirect':redirect})
        # Only commit after successful device discovery. Existing working account survives failures.
        remove(path,'player_state')
        write(path,'account',{'enabled':True,'email':p['email'],'credentials':result['credentials']})
        write(path,'inventory',{'status':'ok','at':time.time(),'players':result['players']})

def request(path,op,target='',action='',phrase='',volume=None):
    with LOCK:
        a=read(path,'account'); inv=read(path,'inventory')
        if not a.get('enabled'):raise ValueError('Alexa ist nicht eingerichtet.')
        if op=='discover' and time.time()-inv.get('at',0)<60:
            if inv.get('status')=='ok':return inv
            raise ValueError('Alexa vorübergehend nicht verfügbar.')
        if op not in ('discover','state','command'):raise ValueError('Ungültige Aktion.')
        if op!='discover' and target not in {p['id'] for p in players(path) if p['available']}:raise ValueError('Lautsprecher nicht verfügbar. Geräte aktualisieren.')
        if op=='command':
            if action not in ('play','pause','toggle','next','previous','volume','amazon_music','tunein'):raise ValueError('Ungültige Aktion.')
            if action=='volume' and (not isinstance(volume,int) or not 0<=volume<=100):raise ValueError('Ungültige Lautstärke.')
            if action in ('amazon_music','tunein') and (not 1<=len(phrase.strip())<=200 or any(ord(c)<32 for c in phrase)):raise ValueError('Suchbegriff erforderlich.')
        try:result=run(path,{'op':op,'credentials':a['credentials'],'email':a['email'],'target':target,'action':action,'phrase':phrase,'volume':volume})
        except ValueError as exc:
            if 'Anmeldung' in str(exc) or op=='discover':
                write(path,'inventory',{**inv,'status':'auth' if 'Anmeldung' in str(exc) else 'error','at':time.time()})
            if op!='discover':
                states=read(path,'player_state');states.pop(target,None);write(path,'player_state',states)
            raise
        write(path,'inventory',{'status':'ok','at':time.time(),'players':result['players']})
        if 'state' in result:
            states=read(path,'player_state');states[target]={'at':time.time(),**result['state']};write(path,'player_state',states)
        elif op=='command':
            states=read(path,'player_state');states.pop(target,None);write(path,'player_state',states)
        return result

def set_enabled(path,enabled):
    with LOCK:
        a=read(path,'account')
        if not a.get('credentials'):raise ValueError('Alexa ist nicht eingerichtet.')
        write(path,'account',{**a,'enabled':bool(enabled)})
        if not enabled:remove(path,'player_state')
        else:
            inv=read(path,'inventory');write(path,'inventory',{**inv,'status':'pending','at':0})

def disconnect(path):
    with LOCK:
        a=read(path,'account');revoked=False
        if a.get('credentials') and installed():
            try:revoked=bool(run(path,{'op':'disconnect','credentials':a['credentials']}).get('revoked'))
            except ValueError:pass
        PENDING.pop(str(Path(path).resolve()),None)
        for name in ('account','inventory','pending','player_state'):remove(path,name)
        return revoked

def render(path,csrf,language='de'):
    en=language=='en'; t=lambda d,e:e if en else d; e=lambda s:escape(str(s),quote=True)
    form='<form method="post" action="/system/alexa"><input type="hidden" name="csrf_token" value="'+e(csrf)+'">'
    button=lambda op,label:'<button class="secondary" name="operation" value="'+op+'">'+e(label)+'</button>'
    out='<p class="hint">'+t('Experimentell · Inoffizielle Amazon-Schnittstelle. Keine Home-Assistant-Voraussetzung.','Experimental · Unofficial Amazon API. No Home Assistant required.')+'</p>'
    if not installed():return out+'<p>'+t('Optionales Alexa-Modul installieren:','Install optional Alexa module:')+' <code>sudo bash /opt/curnt/scripts/install_alexa.sh</code></p>'
    if not enabled(path) and read(path,'account').get('credentials'):
        return out+form+button('enable',t('Alexa aktivieren','Enable Alexa'))+button('disconnect',t('Verbindung trennen','Disconnect'))+'</form>'
    if not enabled(path) or status(path) in ('auth','error','stale','pending'):
        out+=form+'<label>'+t('Land','Country')+'<select name="domain">'+''.join('<option>'+d+'</option>' for d in DOMAINS)+'</select></label><label>Amazon E-Mail<input type="email" name="email" required maxlength="254" autocomplete="off"></label>'+button('start',t('Mit Amazon verbinden','Connect to Amazon'))+'</form>'
        out+='<p class="hint">'+t('Anmeldung nur über eine lokale, per SSH abgesicherte Verbindung. Anleitung in der Hilfe oben.','Enrollment requires a local SSH-secured connection. See help above.')+'</p>'
        if not enabled(path):return out
    out+=form+button('discover',t('Geräte aktualisieren','Refresh devices'))+button('disable',t('Deaktivieren','Disable'))+button('disconnect',t('Verbindung trennen','Disconnect'))+'</form>'
    saved=read(path,'player_state')
    # Only centrally assigned logical speakers are offered for control.
    from curnt.services import badgeware
    doc=badgeware.load(Path(path)/'tufty_music.json');assigned={};duplicates=set()
    for g in (doc.get('logical_speakers') or {}).values():
        if not isinstance(g,dict):continue
        aid=g.get('routes',{}).get('alexa')
        if aid in assigned:duplicates.add(aid)
        elif aid:assigned[aid]=g.get('name')
    for aid in duplicates:assigned.pop(aid,None)
    for p in players(path):
        out+='<div class="silk-output-row"><strong>'+e(assigned.get(p['id']) or p['name'])+'</strong> · '+t('Verfügbar','Available') if p['available'] else '<div class="silk-output-row"><strong>'+e(assigned.get(p['id']) or p['name'])+'</strong> · '+t('Nicht verfügbar','Unavailable')
        out+='</div>'
        if p['id'] not in assigned or not p['available']:continue
        if p['id'] in saved:out+='<p class="hint">'+e(' · '.join(str(saved[p['id']].get(k,'')) for k in ('state','title','artist') if saved[p['id']].get(k)))+'</p>'
        base=form+'<input type="hidden" name="target" value="'+e(p['id'])+'">'
        out+=base+button('state',t('Status','Status'))+''.join(button(a,l) for a,l in [('play','Play'),('pause','Pause'),('previous',t('Zurück','Previous')),('next',t('Weiter','Next'))])+'</form>'
        out+=base+'<label>'+t('Lautstärke %','Volume %')+'<input name="volume" type="number" min="0" max="100" required></label>'+button('volume',t('Setzen','Set'))+'</form>'
        out+=base+'<label>'+t('Titel oder Radiosender','Title or radio station')+'<input name="phrase" maxlength="200" required></label>'+button('amazon_music','Amazon Music')+button('tunein','TuneIn')+'</form>'
    return out

def enrollment_html(url,csrf):
    e=lambda v:escape(str(v),quote=True)
    return '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="referrer" content="no-referrer"><title>CURNT · Alexa</title><style>body{background:#f7f7f3;color:#0c0c0b;font:15px system-ui;margin:0}main{max-width:620px;margin:48px auto;padding:24px}h1{font-size:24px}p{line-height:1.55}input{display:block;width:100%;box-sizing:border-box;margin:8px 0 16px;padding:8px;border:1px solid #cfcfc6;border-radius:3px}button{background:#0c0c0b;color:white;padding:8px 14px;border:0;border-radius:3px;cursor:pointer}a{color:#3a3a35}</style><body><main><h1>Amazon Alexa verbinden</h1><p>Öffne Amazon im neuen Tab und melde dich dort an. Kopiere anschließend die vollständige Rückleitungsadresse aus der Adresszeile hierher. Keine Cookies und kein Passwort eingeben.</p><p><a target="_blank" rel="noopener noreferrer" href="'+e(url)+'">Amazon öffnen</a></p><form method="post" action="/system/alexa"><input type="hidden" name="csrf_token" value="'+e(csrf)+'"><input type="hidden" name="operation" value="finish"><label>Amazon-Rückleitungsadresse <input type="url" name="redirect" required maxlength="8192" autocomplete="off"></label><button>Verbinden</button></form><p><a href="/?page=integrations">Abbrechen</a></p></main></body></html>'


def schedule(path,op,target=''):
    """Coalesce requests and refresh out-of-band. Never spawn when unconfigured.
    Only selected remotes requesting status cause player polling.
    """
    # Expired registration state is in memory only, never on disk.
    pk=str(Path(path).resolve())
    if LOCK.acquire(blocking=False):
        try:
            if pk in PENDING and time.time()-PENDING[pk].get('at',0)>=600:PENDING.pop(pk,None)
        finally:LOCK.release()
    if not enabled(path) or not installed():return
    key=(str(Path(path).resolve()),op,target)
    if op=='discover':
        inv=read(path,'inventory')
        if inv.get('status')=='auth' or time.time()-inv.get('at',0)<DISCOVERY_INTERVAL:return
    elif target not in {p['id'] for p in players(path) if p['available']}:return
    with POLL_LOCK:
        now=time.monotonic()
        if key in POLL_RUNNING or now-POLL_LAST.get(key,-10000)<(DISCOVERY_INTERVAL if op=='discover' else STATE_INTERVAL):return
        # At most one background request per installation, never a queue of cloud requests.
        if any(k[0]==key[0] for k in POLL_RUNNING):return
        POLL_RUNNING.add(key);POLL_LAST[key]=now
    def refresh():
        try:request(path,op,target)
        except (ValueError,OSError,RuntimeError,KeyError):pass
        finally:
            with POLL_LOCK:POLL_RUNNING.discard(key)
    threading.Thread(target=refresh,daemon=True,name='curnt-alexa-refresh').start()

def remote_state(path,target):
    base={'audio_source':'alexa','source':target or '', 'sources':[], 'playing':None,'ha_state':'unavailable','title':'','artist':'','album':'','track_id':'','cover_reference':'','can_volume':False,'can_shuffle':False,'can_repeat':False,'position':None,'duration':None,'resume_available':False,'playlists':[]}
    if not target:return base
    match=[p for p in players(path) if p['id']==target and p['available']]
    if len(match)!=1:
        schedule(path,'discover');return base
    base.update(sources=[target],source_label=match[0]['name'])
    schedule(path,'state',target)
    saved=read(path,'player_state').get(target,{})
    if time.time()-saved.get('at',0)>60:return base
    state=str(saved.get('state','')).lower();volume=saved.get('volume')
    if state not in ('playing','paused','idle','stopped','finished','buffering'):return base
    state='idle' if state in ('stopped','finished') else state
    return {**base,'playing':state=='playing','ha_state':state,'title':saved.get('title',''),'artist':saved.get('artist',''),'volume':volume if type(volume) in (int,float) and 0<=volume<=100 else None,'can_volume':type(volume) in (int,float) and 0<=volume<=100,'track_id':hashlib.sha256((str(saved.get('title',''))+'\0'+str(saved.get('artist',''))).encode()).hexdigest()[:20] if saved.get('title') else ''}

def remote_command(path,target,payload):
    if not target or not target.startswith('alexa:') or payload.get('source')!=target or payload.get('expected_source',target)!=target or payload.get('audio_source') not in (None,'alexa'):raise ValueError('Alexa-Wiedergabeziel geändert.')
    action=payload.get('action')
    # Resolve toggle in the worker from current provider state, never from cached UI state.
    if action not in ('play','pause','toggle','next','previous','volume'):raise ValueError('Alexa-Funktion nicht verfügbar.')
    try:request(path,'command',target,action,volume=payload.get('value') if action=='volume' else None)
    except ValueError as exc:
        if 'Anfrage fehlgeschlagen' in str(exc):raise RuntimeError('Alexa-Wiedergabeauftrag nicht bestätigt.') from None
        raise
    # No automatic retry of a write. Allow the next visible status request to refresh.
    with POLL_LOCK:POLL_LAST.pop((str(Path(path).resolve()),'state',target),None)
    return {'accepted':True,'confirmed':False}
