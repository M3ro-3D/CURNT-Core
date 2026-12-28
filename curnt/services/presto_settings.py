"""Presto-only settings and activity; node owns inactivity and wake policy."""
from urllib.parse import urlsplit, parse_qs
import hashlib, json
from curnt.services import badgeware, tufty_power

def snapshot(doc,key,item,requested='',extension=None):
    default=badgeware.resolved_fixed_room(doc,key)
    choices=badgeware.presto_room_choices(doc,key)
    rid=requested if requested in choices else default
    return {'room_id':rid,'room_name':doc.get('room_control_rooms',{}).get(rid,{}).get('name',''),
            'music_target':choices.get(rid,{}).get('music_target',item.get('presto_music_target','')), 'default_room_id':default,'rooms':list(choices.values()),
            'timer_rooms':list(badgeware.presto_timer_choices(doc,key,room_choices=choices).values()),
            'brightness':badgeware.display_brightness(doc,key)/100,
            'display_mode':badgeware.display_mode(doc,key),
            'presto_theme':badgeware.presto_theme(doc,key,extension),
            'idle_seconds':badgeware.presto_idle_seconds(doc,key),
            'led_enabled':item.get('caselights_enabled') is True,
            'led_brightness':badgeware.caselight_settings(doc,key)['caselights_brightness'],
            'apps':[item.get('application')=='curnt_music']+[item.get(a+'_enabled') is True for a in ('room','print','timer')]}

def handle(h,path,private):
    doc=badgeware.load(path); header=h.headers.get('Authorization'); key,item=tufty_power.authorized(doc,header)
    if key is None or badgeware.hardware_type(item) not in ('presto','android'): return h.send_json({'error':'unauthorized'},403)
    if badgeware.hardware_type(item)=='android' and h.headers.get('X-CURNT-Android')!='1': return h.send_json({'error':'android_client_required'},403)
    query=parse_qs(urlsplit(h.path).query)
    if query.get('app')==['weather']:
        if h.headers.get('X-CURNT-Android')!='1':return h.send_json({'error':'android_client_required'},403)
        from curnt.services.weather_header import snapshot as weather_snapshot
        return h.send_json(weather_snapshot(doc,item,private,path))
    from curnt.services.theme_extensions import load as load_theme, velvet_led, velvet_spec
    extension=load_theme(path.parent)
    data=snapshot(doc,key,item,h.headers.get('X-CURNT-Room',''),extension)
    if badgeware.hardware_type(item)=='presto':
        from curnt.services.theme_extensions import presto_spec
        data['visual_theme']=presto_spec(data['presto_theme'],extension,velvet_led(path.parent))
    else:
        data['theme_extension']=extension
        data['velvet_theme']=velvet_spec(velvet_led(path.parent))
    from curnt.services.av import enabled as av_enabled
    data['av_enabled']=av_enabled(doc,key,item)
    if h.headers.get('X-CURNT-AV')=='1' and data['av_enabled']:
        if badgeware.hardware_type(item)=='presto':data['apps'].append(True)
        elif badgeware.hardware_type(item)=='android' and item.get('web_remote') is not True:
            # Android index 4 is reserved for its existing Agenda client.
            data['apps'].extend([False,True])
    uid=''
    if h.headers.get('X-CURNT-Android')=='1':
        from curnt.services import android_nfc, nfc_tags
        data['display_name']=item.get('display_name','')
        from curnt.services.weather_header import snapshot as weather_snapshot
        data['header_weather_enabled']=item.get('header_weather_enabled') is True
        if item.get('web_remote') is not True:data['header_weather']=weather_snapshot(doc,item,private,path)
        from curnt.services.spotify_profiles import scope
        data['account_scope']=scope(item)
        data['catalogue_search']=item.get('provider','home_assistant') not in ('radio_browser','alexa')
        data['web_remote']=item.get('web_remote') is True
        data['music_room_selection']=not data['web_remote']
        data['nfc_supported']=not data['web_remote']
        data['room_reminders_supported']=not data['web_remote'] and badgeware.hardware_type(item)=='android' and item.get('room_enabled') is True
        data['nfc_retention_minutes']=nfc_tags.retention_minutes(doc)
        uid=android_nfc.header_uid(h.headers)
        if uid:
            try: dock=android_nfc.resolve(doc,key,uid,h.headers.get('X-CURNT-Room',''))
            except (ValueError,PermissionError):dock=None
            if dock is None:return h.send_json({'error':'NFC room changed'},409)
            data.update(music_target=dock['music_target'],nfc_dock=dock)

    if data['apps'][2]:
        from curnt.services.tufty_print_api import printer_registry
        data['printers']=[{'id':k,'name':v['name']} for k,v in printer_registry(doc,key,item).items()]
    data['language']='en' if private.get('local',{}).get('language')=='en' else 'de'
    app=(query.get('app') or ['menu'])[0]
    check_home=app in ('music','room','print','timer') and query.get('return_home')==['1']
    if check_home:data['home_idle']=False
    try:
        marker=tufty_power.timer_activity_marker(path,key)
        idle=tufty_power.timer_idle(path,key)
        home_music_idle=True
        if data['apps'][0] and (not uid or data['music_target']):
            from curnt.services.tufty_music_api import authenticated_config,get_state,exposed_categories,library_scope
            cfg=authenticated_config(header,doc,data['room_id'],uid)
            from curnt.services.spotify_profiles import scope
            data['account_scope']=scope(cfg)
            data['library_scope']=library_scope(cfg)
            if h.headers.get('X-CURNT-Android')=='1':
                from curnt.services.android_search import available_sources
                data['queue_tracks_supported']=True
                data['music_shortcuts_supported']=True
                data['search_sources']=available_sources(cfg,__import__('curnt.services.tufty_music_api',fromlist=['selected_room']))
                if cfg.get('provider')=='spotify_direct' and cfg.get('combined_music',True):
                    data['search_configured_sources']=['spotify_direct','music_assistant']
                elif cfg.get('provider')=='alexa':data['search_configured_sources']=[]
                else:data['search_configured_sources']=[cfg.get('provider','home_assistant')]
                data['search_missing_sources']=[v for v in data['search_configured_sources'] if v not in data['search_sources']]
            if item.get('web_remote') is True and query.get('metadata')==['1']:return h.send_json(data)
            music=get_state(cfg,private)
            if h.headers.get('X-CURNT-Android')=='1':
                from curnt.services.tufty_music_api import add_bookmark_state
                add_bookmark_state(cfg,private,music,h.headers.get('X-CURNT-Bookmark-Sync')=='1')
                from curnt.services import music_shortcuts,tufty_music_api
                music_shortcuts.state(cfg,music,tufty_music_api)
            data['music_state']=music
            music['account_scope']=data['account_scope']
            data['music_state']['media_categories']=exposed_categories(cfg)
            data['music_state']['podcast_mode']=badgeware.podcast_mode(doc,key) if cfg.get('provider')=='spotify_direct' else 'episodes'
            from curnt.services.raumfeld_radio import sampled
            from curnt.services.tufty_music_api import radio_rooms,radio_target
            rt=radio_target(cfg)
            if rt in radio_rooms(cfg) and not sampled(path.parent,rt):idle=False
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
    dynamic = {'idle','home_idle','music_state','header_weather'}
    static = {k:v for k,v in data.items() if k not in dynamic}
    revision = hashlib.sha256(json.dumps(static,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if query.get('revision') == [revision]:
        data = {k:v for k,v in data.items() if k in dynamic}
        data['unchanged'] = True
    data['revision'] = revision
    h.send_json(data)
