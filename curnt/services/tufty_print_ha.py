"""Read-only HA adapter for the same printer data model; no HA credentials on Tufty."""
import json
import math
import re
from datetime import datetime, timezone
from urllib.request import Request, build_opener, ProxyHandler
from curnt.services.prusalink import NoRedirect, MAX_BODY
from curnt.integrations.home_assistant.discovery import printer_device_groups, entity_device_key, entity_metadata
from curnt.services.data import printer_data
from curnt.models import EntityState
from curnt.features import home_assistant_enabled
from curnt.services.ha_scoped_states import read_many, entity_id


def groups(states):
    states=list(states or [])
    result={}
    for group in printer_device_groups(states):
        if group['provider']!='prusalink': continue
        family=[s for s in states if entity_device_key(s)==group['id']]
        cfg={'name':group['label'],'fields':{},'camera':'','preview':'','provider':'home_assistant'}
        # Device discovery provides membership, but its general-purpose role
        # ranking may assign an unrelated sensor when a field is missing.
        # Only bind actual Prusa roles here; absence must stay absence.
        roles={
            'printer':('printer_state','printer_status','druckerstatus','druckerzustand'),
            'printer_progress':('progress','fortschritt'),
            'printer_material':('material','filament_type'),
            'printer_finish':('print_finish','finish_time','completion_time','druckende','fertigstellung','remaining','restzeit'),
            'printer_nozzle_temperature':('nozzle_temperature','düsentemperatur','dusentemperatur'),
            'printer_bed_temperature':('heatbed_temperature','bed_temperature','heizbetttemperatur'),
            'name':('filename','file_name','print_file','dateiname'),
            'elapsed':('print_time','elapsed','time_printing','druckzeit'),
            'remaining':('remaining','restzeit'),
            'job_start':('start_time','job_start','print_start','druckbeginn'),
        }
        for s in family:
            eid=s.get('entity_id',''); meta=entity_metadata(s); attrs=s.get('attributes') or {}
            if not re.fullmatch(r'[a-z_]+\.[a-z0-9_]+',eid): continue
            text=' '.join(str(x or '') for x in (eid,meta.get('entity_name'),attrs.get('friendly_name'))).lower().replace(' ','_').replace('-','_')
            if eid.startswith(('camera.','image.')) and any(x in text for x in ('preview','thumbnail','vorschau')): cfg['preview']=eid
            if not eid.startswith('sensor.'): continue
            for field,terms in roles.items():
                if field in ('printer_nozzle_temperature','printer_bed_temperature') and any(x in text for x in ('target','ziel','setpoint','soll')): continue
                if any(x in text for x in terms) or (field=='printer' and attrs.get('device_class')=='enum' and eid==group['fields'].get('printer')):
                    cfg['fields'].setdefault(field,eid)
        if not {'printer','printer_progress'} <= cfg['fields'].keys(): continue
        result[group['id']]=cfg
    return result


class HAClient:
    def __init__(self,config,private):
        ha=private.get('home_assistant') or {}
        if not home_assistant_enabled(private) or not ha.get('url') or not ha.get('token'): raise ValueError('HA unavailable')
        self.config=config; self.url=ha['url'].rstrip('/'); self.token=ha['token']; self.opener=build_opener(ProxyHandler({}),NoRedirect())

    def request(self,path,binary=False):
        if binary:
            if not re.fullmatch(r'/api/(camera_proxy/camera|image_proxy/image)\.[a-z0-9_]+',path): raise ValueError('Invalid image entity')
        elif not re.fullmatch(r'/api/states/[a-z_]+\.[a-z0-9_]+',path): raise ValueError('Invalid HA path')
        req=Request(self.url+path,headers={'Authorization':'Bearer '+self.token})
        with self.opener.open(req,timeout=5) as resp:
            raw=resp.read(MAX_BODY+1)
            if len(raw)>MAX_BODY: raise ValueError('Response too large')
        return raw if binary else json.loads(raw)

    def state(self):
        fields=self.config['fields']
        states={eid:EntityState.from_ha(s) for eid,s in read_many(lambda eid: self.request('/api/states/'+entity_id(eid)),(eid for eid in fields.values() if eid)).items()}
        main=states.get(fields.get('printer'))
        if not main or main.state.lower() in ('unknown','unavailable'): raise ConnectionError('Printer unavailable')
        info=printer_data(states,fields,provider='prusalink') or {}
        def value(k):
            s=states.get(fields.get(k)); return s.state if s and s.state not in ('unknown','unavailable') else None
        def duration(k):
            s=states.get(fields.get(k))
            if not s: return None
            try: return max(0,int(float(s.state)*{'min':60,'h':3600,'d':86400}.get(s.attributes.get('unit_of_measurement'),1)))
            except (ValueError,TypeError): return None
        remaining=duration('remaining')
        if remaining is None and info.get('finish'):
            remaining=max(0,int((info['finish']-datetime.now(timezone.utc)).total_seconds()))
        elapsed=duration('elapsed')
        if elapsed is None and value('job_start') and info.get('status')=='printing':
            try: elapsed=max(0,int((datetime.now(timezone.utc)-datetime.fromisoformat(value('job_start').replace('Z','+00:00'))).total_seconds()))
            except (ValueError,TypeError): pass
        preview=self.config.get('preview','') if info.get('status') in ('printing','paused') else ''
        thumbnail=('/api/camera_proxy/' if preview.startswith('camera.') else '/api/image_proxy/')+preview if preview else None
        # Distinguish an unavailable progress sensor from an actual 0 % sample.
        progress=None
        if info.get('status') in ('printing','paused'):
            for raw in (value('printer_progress'),main.attributes.get('progress')):
                try:
                    parsed=float(raw)
                    if math.isfinite(parsed) and 0<=parsed<=100:
                        progress=parsed
                        break
                except (ValueError,TypeError):
                    pass
        return dict(state=info.get('status',main.state).upper(),job_id=None,name=value('name') or '',progress=progress,remaining=remaining,elapsed=elapsed,material=info.get('material'),nozzle=info.get('nozzle'),bed=info.get('bed'),thumbnail=thumbnail)
