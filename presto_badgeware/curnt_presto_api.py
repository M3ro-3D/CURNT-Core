import time
try:
    import curnt_shared_config as cfg
except ImportError:
    cfg = None

requested_room=""

# Shared CURNT transport checks both the installation CA and the fixed TLS identity.
async def get(path, payload=None, binary=False):
    import network
    from curnt_presto_transport import request
    if not cfg or not cfg.SERVER_URL or not cfg.API_TOKEN or not cfg.TLS_CA_DER_B64:
        raise ValueError('Konfiguration fehlt')
    wlan = network.WLAN(network.STA_IF)
    if not wlan.isconnected():
        raise OSError('WLAN nicht erreichbar')
    if time.localtime()[0] < 2025:
        raise OSError("Device clock not synchronized")
    headers={'Authorization':'Bearer '+cfg.API_TOKEN,'Content-Type':'application/json','X-CURNT-Presto':'1','X-CURNT-AV':'1'}
    if requested_room:headers['X-CURNT-Room']=safe_id(requested_room)
    startup=path=='music/command' and isinstance(payload,dict) and payload.get('action') in ('play_media','play_playlist','resume_episode','bookmark_resume','bookmark_from_start','series_play','shortcut_play')
    if startup:
        r = await request(cfg.SERVER_URL, '/api/tufty/'+path, payload,headers,cfg.TLS_CA_DER_B64,timeout_ms=65000)
    else:
        r = await request(cfg.SERVER_URL, '/api/tufty/'+path, payload,headers,cfg.TLS_CA_DER_B64)
    try:
        if r.status_code == 409:
            try: error=r.json().get('error','')
            except Exception: error=''
            if error=='app_not_configured': raise ValueError('app_not_configured')
        if r.status_code != 200:
            try:
                doc=r.json();detail=doc.get('error','');hint=doc.get('diagnostic') or {}
                if hint.get('de') and hint.get('en'):detail+=' |DIAG|'+hint['de']+'|DIAG|'+hint['en']
            except Exception: detail=''
            raise ValueError('Master HTTP %s: %s' % (r.status_code,detail))
        return unpack_artwork(r.content) if binary else r.json()
    finally:
        r.close()

def safe_id(value):
    if not value or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in value):
        raise ValueError('Ungueltige ID')
    return value

def brightness(value):
    return value/100 if isinstance(value,(int,float)) and not isinstance(value,bool) and 0<=value<=100 else None

def unpack_artwork(body):
    import json
    if len(body)<4:raise ValueError('Invalid artwork packet')
    n=int.from_bytes(body[:4],'big')
    if not 0<n<=4096 or 4+n>len(body):raise ValueError('Invalid artwork metadata')
    meta=json.loads(body[4:4+n]);a=meta.get('jpeg_length');b=meta.get('patch_length')
    if type(a) is not int or type(b) is not int or min(a,b)<0 or 4+n+a+b!=len(body):raise ValueError('Invalid artwork lengths')
    meta['jpeg_raw']=memoryview(body)[4+n:4+n+a];meta['time_patch_raw']=memoryview(body)[4+n+a:]
    return meta

async def artwork(path):
    try:return await get(path+'&format=binary',binary=True)
    except ValueError as exc:
        if 'Master HTTP 400' not in str(exc):raise
        return await get(path)  # mixed-version master

async def settings(page,revision=''):
    path='presto/settings?app='+('menu' if page<0 else ('music','room','print','timer','av')[page]+'&return_home=1')
    if revision:path+='&revision='+safe_id(revision)
    return await get(path)

async def read(page, room_id='', printer_index=0, printers=None):
    if page==0: return await get('music/state')
    if page==1:
        if not room_id: raise ValueError('room_not_assigned')
        data=await get('room/state?room='+safe_id(room_id));data['_room_id']=room_id
        return data
    if page==2:
        if printers is None:
            s=await get('print/printers'); printers=s.get('printers',[])
        if not printers: raise ValueError('no_printer')
        pid=safe_id(printers[printer_index%len(printers)]['id'])
        data=await get('print/state?printer='+pid);data['_printer_id']=pid;data['_printers']=printers
        return data
    if page==4:
        if not room_id:return {'activities':[]}
        return await get('av/state?room='+safe_id(room_id))
    return await get('timer/state')
