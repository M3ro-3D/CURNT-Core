#!/usr/bin/env python3
from datetime import datetime
from curnt.web_i18n import translate_html
from curnt.web_setup_aux_views import render_setup_wizard
from curnt.web_setup import SETUP_STEPS
from curnt.overview_refresh import overview_event_light_active
from curnt.models import EntityState

assert SETUP_STEPS == ("Dieses CURNT", "Hardware", "Verbindung", "Module", "Fertig")
for step in range(6):
    de = render_setup_wizard(step)
    en = translate_html(de, "en")
    assert 'lang="en"' in en
    for stale in ("Dieses CURNT", "Grundinstallation abschließen"):
        assert stale not in en
assert "Anzeige" not in SETUP_STEPS
# Event light no longer has a second hidden clock policy; night remains veto.
config={"display_design":{"mode":"overview"},"overview":{"refresh_mode":"event","refresh_event_entity":"binary_sensor.motion","event_light_enabled":True,"event_light_start":"23:59","event_light_end":"00:00"}}
states={"binary_sensor.motion":EntityState(entity_id="binary_sensor.motion",state="on",attributes={})}
now=datetime(2026,9,17,12,0)
assert overview_event_light_active(config,states,now,night_active=False)
assert not overview_event_light_active(config,states,now,night_active=True)
print("0.6.14rc1 web/setup UX contract: OK")
