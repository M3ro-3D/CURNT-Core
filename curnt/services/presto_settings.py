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
    data['language']='en' if private.get('local',{}).get('language')=='en' else 'de'
    app=(parse_qs(urlsplit(h.path).query).get('app') or ['menu'])[0]
    try:
        marker=tufty_power.timer_activity_marker(path,key)
        idle=tufty_power.timer_idle(path,key)
        if data['apps'][0]:
            from curnt.services.tufty_music_api import authenticated_config,get_state
            cfg=authenticated_config(header,doc,data['room_id'])
            scope=[cfg.get('provider'),cfg.get('entity_id'),cfg.get('media_categories'),cfg.get('media_sort'),cfg.get('podcast_mode')]
            # Never include credentials in a client-visible revision. A direct token
            # refresh can invalidate the cache too; this is conservative.
            if cfg.get('provider')=='spotify_direct':
                from curnt.services import spotify_direct
                try:
                    stat=spotify_direct.TOKEN_PATH.stat();scope.extend([stat.st_mtime_ns,stat.st_size])
                except (AttributeError,OSError):pass
            data['library_scope']=hashlib.sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()
            music=get_state(cfg,private)
            data['music_state']=music
            data['music_state']['media_categories']=badgeware.media_categories(doc,key)
            data['music_state']['podcast_mode']=badgeware.podcast_mode(doc,key) if cfg.get('provider')=='spotify_direct' else 'episodes'
            if music.get('playing') is True and (not data['music_target'] or music.get('source')==data['music_target']): idle=False
            elif music.get('playing') is not False and music.get('playing') is not True: idle=False
        if app=='print': idle=idle and tufty_power.print_idle(path,header,private,item)
        idle=idle and marker==tufty_power.timer_activity_marker(path,key) and tufty_power.timer_idle(path,key)
        data['idle']=bool(idle)
    except Exception:
        data['idle']=False
    h.send_json(data)
