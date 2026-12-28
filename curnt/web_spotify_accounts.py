"""Task-oriented Spotify account setup. Credentials stay on the Master."""
from html import escape
from pathlib import Path
from curnt.services import spotify_direct as direct, spotify_profiles as profiles
from urllib.parse import urlsplit

def render(path,csrf,language='de',pending=None,extra_html=''):
    path=Path(path);pending=pending or {};en=language=='en';t=lambda de,eng:eng if en else de;e=lambda value:escape(str(value),quote=True)
    records={slot:direct.credentials(profiles.token_path(slot,path)) for slot in profiles.SLOTS}
    hidden='<input type="hidden" name="csrf_token" value="'+e(csrf)+'">'
    def form(action,slot,content,attrs=''):
        return '<form method="post" action="/system/spotify/'+action+'" '+attrs+'>'+hidden+'<input type="hidden" name="spotify_profile" value="'+e(slot)+'">'+content+'</form>'
    out='<section id="spotify-system"><h3>'+t('Spotify-Konten','Spotify accounts')+'</h3>'
    out+='<p class="hint">'+t('Jede Fernbedienung kann ein eigenes Spotify-Konto nutzen. Die Verbindung wird hier einmal eingerichtet.','Each remote can use its own Spotify account. Set up the connection here once.')+'</p>'
    for slot,auth in records.items():
        connected=bool(auth.get('refresh_token'));other=records['second' if slot=='default' else 'default']
        if not connected and slot=='second' and not other.get('refresh_token'):continue
        app=auth if auth.get('client_id') else other
        reuse=bool(app.get('client_id') and app.get('redirect_uri'))
        label=profiles.display_label(slot,path,language)
        if connected:
            out+='<div class="spotify-account"><div class="spotify-account-heading"><strong>'+e(label)+'</strong><span class="spotify-account-state">'+t('Autorisiert','Authorized')+'</span></div><div class="spotify-account-actions">'
            out+=form('test',slot,'<button class="secondary">'+t('Verbindung prüfen','Check connection')+'</button>')
            if reuse:
                out+=form('start',slot,'<input type="hidden" name="reuse_spotify_app" value="1"><button class="secondary">'+t('Neu verbinden','Reconnect')+'</button>','target="_blank" data-spotify-authorize')
            out+=form('disconnect',slot,'<button class="spotify-remove" type="submit">'+t('Trennen','Disconnect')+'</button>','onsubmit="return confirm(\''+t('Spotify-Verbindung wirklich trennen?','Disconnect Spotify account?')+'\')"')
            out+='</div>'
            from curnt.services.spotify_listening import enabled
            checked=' checked' if enabled(profiles.token_path(slot,path)) else ''
            out+=form('series-settings',slot,'<label class="spotify-series-option"><input type="checkbox" name="series_enabled" value="1"'+checked+'><span>'+t('Hörspiel-Serien aktivieren','Enable audio series')+'</span></label><p class="hint">'+t('Folgen verwalten und Hörfortschritt merken. Beim Deaktivieren bleiben gespeicherte Serien erhalten.','Manage episodes and keep listening progress. Disabling preserves saved series.')+'</p><button class="secondary" type="submit">'+t('Speichern','Save')+'</button>','class="spotify-series-settings"')
            from curnt.services.spotify_connect_grant import enabled as connect_enabled
            recovery_enabled=connect_enabled(profiles.token_path(slot,path))
            out+='<details><summary>'+t('Automatische Lautsprecher-Aktivierung','Automatic speaker activation')+' · '+t('Aktiv' if recovery_enabled else 'Aus','Enabled' if recovery_enabled else 'Off')+'</summary>'
            out+='<p class="hint">'+t('Wenn ein bekannter Raumfeld-/Teufel-Lautsprecher in Spotify fehlt, kann CURNT ihn beim Wiedergabestart lokal erneut anmelden. Dafür erhält nur dieser Lautsprecher bei Bedarf einen kurzlebigen Streaming-Token über unverschlüsseltes HTTP im privaten Heimnetz. Die separate Streaming-Freigabe bleibt auf dem Master. Keine Anmeldung im Hintergrund.','If a known Raumfeld/Teufel speaker is missing from Spotify, CURNT can activate it when playback is requested. Only that speaker receives a short-lived streaming token over unencrypted HTTP on your private LAN. The separate streaming grant stays on the Master. No background logins.')+'</p>'
            if recovery_enabled:
                out+=form('connect-disable',slot,'<button class="secondary">'+t('Aktivierung abschalten','Disable activation')+'</button>')
            else:
                out+=form('connect-enable',slot,'<label class="spotify-series-option"><input type="checkbox" name="allow_local_streaming" value="1" required><span>'+t('Lokale Übertragung erlauben','Allow local token transfer')+'</span></label><button class="secondary">'+t('Streaming-Freigabe erteilen','Authorize streaming')+'</button>','target="_blank" data-spotify-authorize')
            out+='</details>'
        else:
            title=t('Weiteres Konto hinzufügen','Add another account') if other.get('refresh_token') else t('Spotify-Konto verbinden','Connect Spotify account')
            out+='<div class="spotify-account"><strong>'+title+'</strong>'
            if reuse:
                out+='<p class="hint">'+t('Die vorhandene Spotify-App wird wiederverwendet. Melde dich auf der Spotify-Seite mit dem anderen Konto an. Falls das falsche Konto angezeigt wird, bei Spotify abmelden und erneut starten.','The existing Spotify app is reused. Sign in with the other account on Spotify. If the wrong account is shown, sign out of Spotify and restart.')+'</p>'
                out+=form('start',slot,'<input type="hidden" name="reuse_spotify_app" value="1"><button>'+title+'</button>','target="_blank" data-spotify-authorize')
        # App setup is only needed the first time (or deliberate advanced changes).
        setup='<div class="spotify-fields"><label>Client-ID<input name="spotify_client_id" value="'+e(app.get('client_id',''))+'" required autocomplete="off"></label><label>Redirect-URI<input name="spotify_redirect_uri" value="'+e(app.get('redirect_uri') or direct.LOOPBACK_REDIRECT)+'" required></label></div>'
        setup+='<p class="hint">'+t('Die Redirect-URI muss exakt in deiner Spotify-Developer-App hinterlegt sein.','The redirect URI must match your Spotify developer app exactly.')+'</p><button>'+t('Bei Spotify anmelden','Sign in to Spotify')+'</button>'
        from curnt.web_help import help_trigger
        out+='<details'+(' open' if not reuse else '')+'><summary>'+t('Spotify-App einrichten' if not reuse else 'Erweiterte Verbindungseinstellungen','Set up Spotify app' if not reuse else 'Advanced connection settings')+'</summary>'+help_trigger('spotify-developer',t('Einrichtungshilfe','Setup help'))+form('start',slot,setup,'target="_blank" data-spotify-authorize')+'</details>'
        # The callback belongs to the same account as the authorization.
        active=bool(pending) and pending.get('account','default')==slot
        out+='<details class="spotify-finish" id="spotify-finish-'+e(slot)+'"'+(' open' if active else '')+'><summary>'+t('Anmeldung abschließen','Finish sign-in')+'</summary><p class="hint">'+t('Bei einer lokalen Rücksprungadresse kopiere die vollständige Adresse aus dem Spotify-Tab hierher. Bei HTTPS ist das Konto automatisch verbunden.','For a local callback, paste the complete address from the Spotify tab here. HTTPS connects automatically.')+'</p>'
        out+=form('complete',slot,'<label>'+t('Adresse aus dem Spotify-Tab','Address from Spotify tab')+'<input name="spotify_callback_url" autocomplete="off" spellcheck="false" required placeholder="http://127.0.0.1:8765/system/spotify/callback?…"></label><button>'+t('Konto verbinden','Connect account')+'</button>')+'</details></div>'
    out+='<details><summary>'+t('Wiedergabegeräte aktualisieren','Refresh playback devices')+'</summary><p class="hint">'+t('Falls ein Lautsprecher fehlt, kann CURNT ihn nach erteilter Streaming-Freigabe beim Wiedergabestart aktivieren. Hier lässt sich die Geräteliste separat aktualisieren.','With a streaming grant, CURNT can activate a missing speaker on playback. You can refresh the device list separately here.')+'</p>'
    for slot,auth in records.items():
        if auth.get('refresh_token'):out+=form('devices',slot,'<button class="secondary">'+e(profiles.display_label(slot,path,language))+' · '+t('Aktualisieren','Refresh')+'</button>')
    out+='</details>'+extra_html+'</section>'+STYLE+SCRIPT
    return out

STYLE="""<style>
#spotify-system .spotify-account{padding:18px 0;margin:0;border-bottom:1px solid var(--line);background:transparent} #spotify-system .spotify-finish{margin-top:14px;padding:12px 0;border-top:1px solid var(--line)} #spotify-system .spotify-finish[open]{background:transparent} #spotify-system .spotify-finish input{display:block;width:100%;margin:8px 0 12px}
#spotify-system .spotify-account-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}
#spotify-system .spotify-account-state{color:#32643c;font-size:.8rem}
#spotify-system .spotify-account-actions{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
#spotify-system .spotify-account-actions form{padding:0!important;margin:0!important}
#spotify-system .spotify-series-settings{padding:12px 0!important;margin:8px 0!important;border-top:1px solid var(--line)}
#spotify-system .spotify-series-option{display:flex;align-items:center;gap:10px;font-weight:600;width:fit-content}
#spotify-system .spotify-series-option input{width:auto;margin:0;flex:none}
#spotify-system .spotify-remove{background:transparent!important;color:#934343!important}
#spotify-system .spotify-fields{display:grid;grid-template-columns:1fr 1.4fr;gap:10px}
#spotify-system .spotify-fields input{width:100%;min-width:0}
@media(max-width:600px){#spotify-system .spotify-fields{grid-template-columns:1fr}}
</style>"""
SCRIPT="""<script>(()=>{document.querySelectorAll('[data-spotify-authorize]').forEach(form=>form.addEventListener('submit',()=>{const finish=form.closest('.spotify-account')?.querySelector('.spotify-finish');if(!finish)return;document.querySelectorAll('.spotify-finish').forEach(node=>node.open=node===finish);setTimeout(()=>finish.scrollIntoView({block:'nearest'}),50);}));})();</script>"""
