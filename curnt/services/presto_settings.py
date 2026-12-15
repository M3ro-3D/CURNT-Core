"""Presto-only settings and activity; node owns inactivity and wake policy."""
from urllib.parse import urlsplit, parse_qs
import hashlib, json
from curnt.services import badgeware, tufty_power

def snapshot(doc,key,item,requested=''):
    default=badgeware.resolved_fixed_room(doc,key)
    choices=badgeware.presto_room_choices(doc,key)
    rid=requested if requested in choices else default
    return {'room_id':rid,'room_name':doc.get('room_control_rooms',{}).get(rid,{}).get('name',''),
            'music_target':item.get('presto_music_target','') if rid==default else choices[rid]['music_target'], 'default_room_id':default,'rooms':list(choices.values()),
            'timer_rooms':list(badgeware.presto_timer_choices(doc,key).values()),
            'brightness':badgeware.display_brightness(doc,key)/100,
            'display_mode':badgeware.display_mode(doc,key),
            'idle_seconds':badgeware.presto_idle_seconds(doc,key),
            'led_enabled':item.get('caselights_enabled') is True,
            'led_brightness':badgeware.caselight_settings(doc,key)['caselights_brightness'],
            'apps':[item.get('application')=='curnt_music']+[item.get(a+'_enabled') is True for a in ('room','print','timer')]}

def handle(h,path,private):
    doc=badgeware.load(path); header=h.headers.get('Authorization'); key,item=tufty_power.authorized(doc,header)
    if key is None or badgeware.hardware_type(item)!='presto': return h.send_json({'error':'unauthorized'},403)
    data=snapshot(doc,key,item,h.headers.get('X-CURNT-Room',''))
    if data['apps'][2]:
        from curnt.services.tufty_print_api import printer_registry
        data['printers']=[{'id':k,'name':v['name']} for k,v in printer_registry(doc,key,item).items()]
    data['language']='en' if private.get('local',{}).get('language')=='en' else 'de'
    query=parse_qs(urlsplit(h.path).query)
    app=(query.get('app') or ['menu'])[0]
    check_home=app in ('music','room','print','timer') and query.get('return_home')==['1']
    if check_home:data['home_idle']=False
    try:
        marker=tufty_power.timer_activity_marker(path,key)
        idle=tufty_power.timer_idle(path,key)
        home_music_idle=True
        if data['apps'][0]:
            from curnt.services.tufty_music_api import authenticated_config,get_state,exposed_categories,library_scope
            cfg=authenticated_config(header,doc,data['room_id'])
            data['library_scope']=library_scope(cfg)
            music=get_state(cfg,private)
            data['music_state']=music
            data['music_state']['media_categories']=exposed_categories(cfg)
            data['music_state']['podcast_mode']=badgeware.podcast_mode(doc,key) if cfg.get('provider')=='spotify_direct' else 'episodes'
            from curnt.services.raumfeld_radio import sampled
            from curnt.services.tufty_music_api import radio_rooms
            if data['music_target'] in radio_rooms(cfg) and not sampled(path.parent,data['music_target']):idle=False
            home_music_idle=(music.get('playing') is False and music.get('ha_state') in ('idle','off','standby','paused') and music.get('raumfeld_job')!='pending')
            if music.get('playing') is True and (not data['music_target'] or music.get('source')==data['music_target']): idle=False
            elif music.get('playing') is not False and music.get('playing') is not True: idle=False
        if app=='print': idle=idle and tufty_power.print_idle(path,header,private,item)
        idle=idle and marker==tufty_power.timer_activity_marker(path,key) and tufty_power.timer_idle(path,key)
        data['idle']=bool(idle)
        # Return-to-menu is stricter than display standby: every configured
        # printer must be idle even outside Print Monitor. Preserve the old
        # standby decision and avoid extra printer work for old clients/menu.
        if check_home and idle and home_music_idle:
            try:
                printers_idle=app=='print' or tufty_power.print_idle(path,header,private,item)
                data['home_idle']=bool(printers_idle and marker==tufty_power.timer_activity_marker(path,key) and tufty_power.timer_idle(path,key))
            except Exception:
                data['home_idle']=False
    except Exception:
        data['idle']=False
    dynamic = {'idle','home_idle','music_state'}
    static = {k:v for k,v in data.items() if k not in dynamic}
    revision = hashlib.sha256(json.dumps(static,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if query.get('revision') == [revision]:
        data = {k:v for k,v in data.items() if k in dynamic}
        data['unchanged'] = True
    data['revision'] = revision
    h.send_json(data)
