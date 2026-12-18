"""Read-only initial app configuration check. Never treat bad credentials as disabled."""
from curnt.services import badgeware
from curnt.services.tufty_power import authorized

ROUTES = {'/api/tufty/music/state':'music', '/api/tufty/room/rooms':'room',
          '/api/tufty/print/printers':'print', '/api/tufty/timer/state':'timer'}

def check(path, header, app):
    doc = badgeware.load(path)
    key,item = authorized(doc,header)
    if key is None: return False  # existing authentication rules remain authoritative
    cfg = doc if key == 'legacy' else item
    if app == 'music':
        if item.get('application','curnt_music') != 'curnt_music': return True
        if cfg.get('provider')=='alexa':
            from curnt.services import alexa
            return not alexa.enabled(path.parent)
        if cfg.get('provider')=='music_assistant':
            from curnt.services import music_assistant as ma
            return not ma.enabled(path.parent)
        if cfg.get('provider')=='radio_browser':
            from curnt.services import radio_browser, ard_sounds
            return not (radio_browser.configured(path.parent) or ard_sounds.targets(path.parent))
        if cfg.get('provider','home_assistant') == 'home_assistant': return not bool(cfg.get('entity_id'))
        if cfg.get('provider') == 'spotify_direct':
            from curnt.services.spotify_direct import authorized_client_id
            return not bool(authorized_client_id(path.parent/'spotify_direct_tokens.json'))
        return True
    if app in ('room','print','timer'): return cfg.get(app+'_enabled') is not True
    return False
