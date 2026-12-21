"""Optional AlexaPy process. No imports or network traffic in the main runtime.
The parent sends credential material via stdin; stdout is a private JSON pipe.
"""
import asyncio, json, os, sys
from types import SimpleNamespace
from urllib.parse import urlsplit

DOMAINS={'amazon.de','amazon.com','amazon.co.uk','amazon.fr','amazon.it','amazon.es','amazon.ca','amazon.com.au','amazon.co.jp'}

def cluster_ids(value):
    if not isinstance(value,list):return None
    ids=[]
    for item in value:
        sid=item if isinstance(item,str) else item.get('serialNumber') if isinstance(item,dict) else None
        if not isinstance(sid,str) or not sid or len(sid)>120:return None
        ids.append(sid)
    return list(dict.fromkeys(ids))

def player_rows(raw):
    if not isinstance(raw,list):raise ValueError('invalid_devices')
    rows=[]; seen=set()
    for r in raw:
        if not isinstance(r,dict):continue
        sid=r.get('serialNumber'); family=r.get('deviceFamily'); caps=r.get('capabilities') or []
        if not isinstance(sid,str) or not sid or len(sid)>120 or not isinstance(caps,list) or 'MUSIC_SKILL' not in caps or family not in ('ECHO','KNIGHT') or r.get('clusterMembers') or not r.get('deviceType'):continue
        if sid in seen:raise ValueError('ambiguous_devices')
        seen.add(sid)
        rows.append({'id':'alexa:'+sid,'name':str(r.get('accountName') or 'Echo')[:160],'available':r.get('online') is True,'grouped':bool(r.get('parentClusters')),'parent_clusters':cluster_ids(r.get('parentClusters',[])),'device_type':r['deviceType'],'family':family,'locale':r.get('locale') or 'de-DE'})
    return rows

def state_row(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get('playerInfo'),dict):return {'state':'unknown','title':'','artist':''}
    p=raw['playerInfo']; info=p.get('infoText') or {}; vol=p.get('volume') or {}
    return {'state':str(p.get('state') or 'unknown')[:24],'title':str(info.get('title') or '')[:250],'artist':str(info.get('subText1') or '')[:250],'volume':vol.get('volume') if isinstance(vol.get('volume'),(int,float)) else None}

async def execute(req):
    from alexapy import EnrollmentFlow, DeviceCredentials, AlexaLogin, AlexaAPI
    import aiohttp
    op=req['op']
    if op=='start':
        if req['domain'] not in DOMAINS:raise ValueError('invalid_domain')
        flow=EnrollmentFlow(req['domain']); url=flow.oauth_url; parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.hostname not in {req['domain'],'www.'+req['domain']}:raise ValueError('invalid_login_url')
        return {'flow':flow.to_state(),'url':url}
    if op=='finish':
        flow=EnrollmentFlow.from_state(req['flow']); domain=req['domain']; u=urlsplit(req['redirect'])
        if domain not in DOMAINS or u.scheme!='https' or u.hostname not in {domain,'www.'+domain} or u.path!='/ap/maplanding' or u.username or u.password:raise ValueError('invalid_redirect')
        code=flow.parse_redirect_url(req['redirect'])
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
            creds=await flow.async_register(session,code)
        req={**req,'credentials':creds.as_dict()}; op='discover'
    elif op=='disconnect':
        from alexapy import TokenManager
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            return {'revoked':await TokenManager(DeviceCredentials.from_dict(req['credentials'])).async_deregister(session)}
    creds=DeviceCredentials.from_dict(req['credentials']); domain=creds.domain
    if domain not in DOMAINS:raise ValueError('invalid_domain')
    # Use AlexaPy's existing verified-session API; never fall back to password login.
    login=AlexaLogin(domain,req['email'],'',lambda f:os.path.join(req['scratch'],os.path.basename(f)),oauth={'refresh_token':creds.refresh_token,'mac_dms':creds.mac_dms},uuid=creds.serial,oauth_login=True)
    try:
        if not await login.refresh_access_token() or not await login.exchange_token_for_cookies() or not await login.get_csrf() or not await login.test_loggedin(rebuild_session=False):raise RuntimeError('auth_unconfirmed')
        raw=await AlexaAPI.get_devices(login); rows=player_rows(raw)
        result={'players':rows}
        if req['op']=='finish':result['credentials']=creds.as_dict()
        if op=='discover':return result
        matches=[r for r in rows if r['id']==req.get('target') and r['available']]
        if len(matches)!=1:raise ValueError('target_unavailable')
        r=matches[0]; serial=r['id'][6:]
        def device_api(sid,typ,family,locale,name):
            device=SimpleNamespace(device_serial_number=sid,_device_serial_number=sid,_device_type=typ,device_type=typ,_device_family=family,device_family=family,_locale=locale,locale=locale,_device_name=name,device_name=name)
            return AlexaAPI(device,login)
        api=device_api(serial,r['device_type'],r['family'],r['locale'],r['name'])
        # parentClusters is inventory topology, not an active session. Query
        # the actual parent before issuing any command which can affect it.
        async def group_session():
            parents=r['parent_clusters']
            if parents is None:raise ValueError('group_unknown')
            active=[]
            for parent in parents:
                matches=[x for x in raw if isinstance(x,dict) and x.get('serialNumber')==parent]
                if len(matches)!=1:raise ValueError('group_unknown')
                node=matches[0]
                if serial not in (cluster_ids(node.get('clusterMembers')) or []) or not node.get('deviceType'):
                    raise ValueError('group_unknown')
                parent_api=device_api(parent,node['deviceType'],node.get('deviceFamily',''),node.get('locale') or 'de-DE',node.get('accountName') or 'Echo group')
                state=state_row(await parent_api.get_state())
                status=state['state'].upper()
                if status in ('PLAYING','BUFFERING','PAUSED'):active.append(state)
                elif status not in ('IDLE','STOPPED','FINISHED'):raise ValueError('group_unknown')
            if len(active)>1:raise ValueError('group_unknown')
            return active[0] if active else None
        if op=='state':
            own=state_row(await api.get_state())
            group=await group_session()
            result['state']={**(group or own),'volume':own.get('volume'),'group_active':bool(group)}
            return result
        if op=='command':
            action=req['action']
            # Physical volume is independent of the group transport.
            if action=='volume':
                await api.set_volume(req['volume']/100)
            else:
                if await group_session():raise ValueError('active_group')
                if action=='toggle':
                    state=state_row(await api.get_state())['state'].upper()
                    if state in ('PLAYING','BUFFERING'):action='pause'
                    elif state in ('PAUSED','IDLE','STOPPED','FINISHED'):action='play'
                    else:raise ValueError('state_unknown')
                if action in ('play','pause','next','previous'):await getattr(api,action)()
                elif action=='amazon_music':await api.play_music('AMAZON_MUSIC',req['phrase'])
                elif action=='tunein':await api.play_music('TUNEIN',req['phrase'])
                else:raise ValueError('invalid_action')
            result['submitted']=True;return result
        raise ValueError('invalid_operation')
    finally:await login.close()

if __name__=='__main__':
    try:
        req=json.load(sys.stdin)
        response=asyncio.run(asyncio.wait_for(execute(req),timeout=40))
        print(json.dumps({'ok':True,**response}))
    except Exception as exc:
        # Never include exceptions, URLs, credentials or response bodies.
        kind=type(exc).__name__
        print(json.dumps({'ok':False,'error':'auth' if kind in ('AuthTerminalError','AlexapyLoginError','EnrollmentError') or str(exc)=='auth_unconfirmed' else str(exc) if str(exc) in ('active_group','group_unknown','state_unknown','target_unavailable') else 'unavailable'}))
