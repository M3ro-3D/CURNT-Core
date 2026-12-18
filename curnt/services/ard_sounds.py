"""Optional Sportschau live audio catalogue. Master-only, no audio relay."""
import datetime as dt
import html
import json
import logging
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from curnt.atomic_io import atomic_write_json
from curnt.services.tufty_cover import NoRedirect
from curnt.version import VERSION

LOG = logging.getLogger(__name__)
API = 'https://api.ardaudiothek.de/graphql'
SHOWS = {'Bundesliga':'urn:ard:show:61fa65e1498e8501',
         '2. Bundesliga':'urn:ard:show:e17e5f2b298779d2',
         'DFB-Pokal':'urn:ard:show:f7112d7712cb5ec0',
         'Champions League':'urn:ard:show:5c1b06ee188f76da'}
QUERY = '''query ($id: ID!) { programSet(id: $id) { title items(offset: 0, first: 20, filter: {itemType: {equalTo: EVENT_LIVESTREAM}}) { nodes { id coreId title publishDate duration audios { url mimeType } } } } }'''
PREFIX = 'ard-sounds:'
ID = re.compile(r'ard-sounds:[0-9]{1,20}\Z')
TTL = 900
IDLE_TTL = 21600
RETRY = 300
MAX_AGE = 1800
_LOCK = threading.Lock()
_BUSY = set()
_ATTEMPT = {}


def file(path): return Path(path)/'ard_sounds.json'


def enabled(path):
    try: return json.loads(file(path).read_text()).get('enabled') is True
    except (OSError,ValueError,AttributeError): return False


def options(path, active):
    atomic_write_json(file(path), {'enabled': bool(active)}, mode=0o600)


def native_rooms(path):
    from curnt.services import raumfeld_radio
    return raumfeld_radio.known_rooms(path) if enabled(path) else []


def targets(path):
    from curnt.services import ha_radio,dlna_radio
    return sorted(set(native_rooms(path)) | set(ha_radio.ard_targets(path)) | set(dlna_radio.targets(path,True))) if enabled(path) else []


def cache_path(path):
    from curnt.services.spotify_runtime import runtime_dir
    return runtime_dir(Path(path))/'ard_sounds_catalogue.json'


def cached(path):
    try:
        data=json.loads(cache_path(path).read_text())
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}


def valid_id(sid):return isinstance(sid,str) and ID.fullmatch(sid) is not None


def safe_url(value):
    if not isinstance(value,str) or len(value)>2048 or any(ord(c)<=32 for c in value):return False
    try:
        u=urlsplit(value)
        return (u.scheme=='https' and bool(re.fullmatch(r'wdr-sportschau-[a-z0-9-]+\.icecastssl\.wdr\.de',u.hostname or '')) and u.port in (None,443) and not u.username and not u.password and not u.fragment and u.path.startswith('/wdr/sportschau/') and '/mp3/' in u.path)
    except ValueError:return False


def parse(data, league):
    if not isinstance(data,dict) or data.get('errors'):raise ValueError('ARD Sounds GraphQL error')
    nodes=data['data']['programSet']['items']['nodes']
    if not isinstance(nodes,list):raise ValueError('Invalid ARD catalogue')
    out=[]
    for node in nodes:
        try:
            sid=PREFIX+str(node['id']); name=str(node['title']).strip()[:180]
            stamp=dt.datetime.fromisoformat(node['publishDate'])
            if stamp.tzinfo is None:continue
            start=stamp.timestamp();duration=node['duration']
            if not valid_id(sid) or not name or type(duration) is not int or not 1<=duration<=21600:continue
            url=next((x['url'] for x in node['audios'] if x.get('mimeType') in ('audio/mp3','audio/mpeg') and safe_url(x.get('url'))),None)
            if not url:continue
            out.append({'id':sid,'name':name,'url':url,'codec':'MP3','logo':'','league':league,'start':start,'end':start+duration,'date':stamp.strftime('%d.%m. %H:%M')})
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError):continue
    return out


def fetch(league, show):
    out=[]; now=time.time()
    # The verified API accepts offset/first. Bounded pagination also covers
    # larger cup rounds; stop once the descending catalogue reaches old games.
    opener=build_opener(ProxyHandler({}),NoRedirect())
    for offset in range(0,80,20):
        query=QUERY.replace('offset: 0','offset: '+str(offset))
        req=Request(API,data=json.dumps({'query':query,'variables':{'id':show}}).encode(),headers={'Content-Type':'application/json','User-Agent':'CURNT/'+VERSION})
        with opener.open(req,timeout=5) as response:
            raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError('ARD response too large')
        data=json.loads(raw);rows=parse(data,league);out.extend(rows)
        nodes=data['data']['programSet']['items']['nodes']
        if len(nodes)<20 or (rows and min(r['end'] for r in rows)<now):break
    return out


def _ttl(group,now,requested):
    if requested or any(r.get('start',0)-7200<=now<r.get('end',0) for r in group.get('rows',[])):return TTL
    return IDLE_TTL


def refresh_if_due(path, *, requested=False):
    """Called by existing radio poller; one bounded refresh, not per remote."""
    if not enabled(path):return
    key=str(path);now=time.time();old=cached(path)
    with _LOCK:
        if key in _BUSY or now-_ATTEMPT.get(key,0)<RETRY:return
        if all(0<=now-old.get(league,{}).get('fetched',0)<_ttl(old.get(league,{}),now,requested) for league in SHOWS):return
        _BUSY.add(key);_ATTEMPT[key]=now
    def run():
        try:
            result=dict(old)
            for league,show in SHOWS.items():
                if not enabled(path):break
                if 0<=time.time()-old.get(league,{}).get('fetched',0)<_ttl(old.get(league,{}),time.time(),requested):continue
                try:result[league]={'fetched':time.time(),'rows':fetch(league,show)}
                except Exception:LOG.warning('ARD Sounds catalogue unavailable: %s',league,exc_info=True)
            if result!=old:atomic_write_json(cache_path(path),result,mode=0o600)
        finally:
            with _LOCK:_BUSY.discard(key)
    threading.Thread(target=run,daemon=True,name='ard-sounds-catalogue').start()


def events(path,now=None,*,fresh=False):
    now=time.time() if now is None else now
    result={}
    for group in cached(path).values():
        if not isinstance(group,dict):continue
        age=now-group.get('fetched',0)
        if age<0 or age>(MAX_AGE if fresh else 86400):continue
        for row in group.get('rows',[]):
            if valid_id(row.get('id')) and safe_url(row.get('url')) and row.get('end',0)>now and row.get('start',0)<=now+7*86400:result[row['id']]=row
    return sorted(result.values(),key=lambda r:(r['start'],r['league'],r['name']))


def row_for(path,sid,*,play=False,now=None):
    now=time.time() if now is None else now
    if play and not enabled(path):raise ValueError('ARD Sounds disabled')
    row=next((r for r in events(path,now,fresh=play) if r['id']==sid),None)
    # publishDate is not guaranteed to be the actual stream opening time.
    # Permit the usual ten-minute lead-in, never a future unrelated stream.
    if play and (not row or not row['start']-600<=now<row['end']):raise ValueError('ARD report not live or catalogue unavailable')
    if play and any(r['id']!=sid and r['url']==row['url'] and r['start']-600<=now<r['end'] for r in events(path,now,fresh=True)):
        raise ValueError('ARD stream assignment ambiguous')
    return row


def favorites(path):
    if not enabled(path):raise ValueError('ARD Sounds disabled')
    # Read the master poller snapshot only; HTTP handlers never fetch ARD.
    now=time.time()
    fresh_ids={r['id'] for r in events(path,now,fresh=True)}
    return [{'id':r['id'],'name':r['date']+' · '+r['name'],'media_type':'football','title':r['name'],'date':r['date'],'available':r['id'] in fresh_ids and r['start']-600<=now<r['end']} for r in events(path,now)]


def render(path,csrf,language):
    t=lambda de,en:en if language=='en' else de
    return ('<form method="post" action="/system/ard-sounds"><input type="hidden" name="csrf_token" value="'+html.escape(csrf,quote=True)+'"><input type="hidden" name="return_page" value="integrations"><label class="integration-toggle"><span>'+t('Fußball-Livereportagen aktivieren','Enable live football audio')+'</span><input type="checkbox" name="enabled" value="1"'+(' checked' if enabled(path) else '')+' onchange="this.form.requestSubmit()"></label><noscript><button>'+t('Speichern','Save')+'</button></noscript><p class="muted">'+t('Sportschau-Einzelspiele und Konferenzen direkt über kompatible Raumfeld-, DLNA- oder Home-Assistant-Audioausgaben.','Sportschau matches and conferences directly on compatible Raumfeld, DLNA or Home Assistant audio outputs.')+'</p></form>')
