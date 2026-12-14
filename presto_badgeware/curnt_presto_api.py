import time
try:
    import curnt_shared_config as cfg
except ImportError:
    cfg = None

requested_room=""

# Shared CURNT transport checks both the installation CA and the fixed TLS identity.
async def get(path, payload=None):
    import network
    from curnt_presto_transport import request
    if not cfg or not cfg.SERVER_URL or not cfg.API_TOKEN or not cfg.TLS_CA_DER_B64:
        raise ValueError('Konfiguration fehlt')
    wlan = network.WLAN(network.STA_IF)
    if not wlan.isconnected():
        raise OSError('WLAN nicht erreichbar')
    if time.localtime()[0] < 2025:
        raise OSError("Device clock not synchronized")
    headers={'Authorization':'Bearer '+cfg.API_TOKEN,'Content-Type':'application/json'}
    if requested_room:headers['X-CURNT-Room']=safe_id(requested_room)
    r = await request(cfg.SERVER_URL, '/api/tufty/'+path, payload,headers,cfg.TLS_CA_DER_B64)
    try:
        if r.status_code == 409:
            try: error=r.json().get('error','')
            except Exception: error=''
            if error=='app_not_configured': raise ValueError('app_not_configured')
        if r.status_code != 200:
            try: detail=r.json().get('error','')
            except Exception: detail=''
            raise ValueError('Master HTTP %s: %s' % (r.status_code,detail))
        return r.json()
    finally:
        r.close()

def safe_id(value):
    if not value or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in value):
        raise ValueError('Ungueltige ID')
    return value

def brightness(value):
    return value/100 if isinstance(value,(int,float)) and not isinstance(value,bool) and 0<=value<=100 else None

async def settings(page):
    return await get('presto/settings?app='+('menu' if page<0 else ('music','room','print','timer')[page]+'&return_home=1'))

async def read(page, room_id='', printer_index=0):
    if page==0: return await get('music/state')
    if page==1:
        if not room_id: raise ValueError('room_not_assigned')
        data=await get('room/state?room='+safe_id(room_id));data['_room_id']=room_id
        return data
    if page==2:
        s=await get('print/printers'); printers=s.get('printers',[])
        if not printers: raise ValueError('no_printer')
        pid=safe_id(printers[printer_index%len(printers)]['id'])
        data=await get('print/state?printer='+pid);data['_printer_id']=pid;data['_printers']=printers
        return data
    return await get('timer/state')
