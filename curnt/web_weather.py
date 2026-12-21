"""Central weather mapping editor for both Master editions."""
from html import escape
import json
from curnt.services import badgeware, weather_header

def render(path,private,csrf,language):
    from curnt.web_setup_cache import load_ha_entity_cache
    from curnt.services.room_control import temperature_sensor
    t=lambda de,en:en if language=='en' else de
    e=lambda v:escape(str(v),quote=True)
    rows,_=load_ha_entity_cache()
    doc=badgeware.load(path)
    entities,fallback=weather_header.mapping(doc,private,path)
    fields=(('temperature','Temperatur-Prognose (DWD)','Temperature forecast (DWD)'),('outside_temperature','Aktuelle Außentemperatur (optional)','Current outdoor temperature (optional)'),('temperature_today_min','Tiefsttemperatur (optional)','Minimum temperature (optional)'),('temperature_today_max','Höchsttemperatur (optional)','Maximum temperature (optional)'),('precipitation_probability','Niederschlagswahrscheinlichkeit','Precipitation probability'),('precipitation','Niederschlagsmenge (Fallback)','Precipitation amount (fallback)'),('weather_forecast','Wetterzustand (optional)','Weather condition (optional)'))
    out='<section id="header-weather"><h2>'+t('Wetter','Weather')+'</h2><p class="hint">'+t('Zentrale Wetterquelle für Android. Verwendet die vorhandenen Home-Assistant-Wetterentitäten (DWD-Stundenreihen). Ohne Außensensor wird die Wettertemperatur verwendet. Min/Max können aus der Stundenreihe berechnet werden.','Central Android weather source. Uses existing Home Assistant weather entities (DWD hourly series). Without an outdoor sensor, the weather temperature is used. Min/max can be derived from the hourly series.')+'</p><form method="post" action="/system/header-weather"><input type="hidden" name="csrf_token" value="'+e(csrf)+'"><input type="hidden" name="return_page" value="system">'
    from curnt.edition import is_core
    if not is_core():
        inherited='header_weather' not in doc
        out+='<p class="hint">'+(t('Aktuell: Wetterzuordnung des Master-E-Inks. Speichern legt eine eigene Android-Zuordnung an.','Current: master E-Ink weather mapping. Saving creates a dedicated Android mapping.') if inherited else t('Aktuell: eigene Android-Zuordnung. Die E-Ink-Einstellungen bleiben unverändert.','Current: dedicated Android mapping. E-Ink settings remain unchanged.'))+'</p>'
    # Reuse the same DWD grouping as the existing weather module. Optional
    # outside sensor is never overwritten by selecting a forecast group.
    from curnt.web_setup import _integration_groups
    from curnt.integrations.home_assistant.discovery import analyze_states
    forecast_fields=tuple(k for k in weather_header.FIELDS if k!='outside_temperature')
    groups=_integration_groups(analyze_states(rows,limit=max(64,len(rows))),forecast_fields) if rows else []
    if groups:
        group_map={str(g['id']):g['fields'] for g in groups}
        out+='<label>'+t('Wetterinstanz automatisch zuordnen','Assign weather instance automatically')+'<select id="header-weather-group" data-map="'+e(json.dumps(group_map,ensure_ascii=False))+'"><option value="">'+t('Instanz auswählen (optional)','Choose instance (optional)')+'</option>'+''.join('<option value="'+e(g['id'])+'">'+e(g['label'])+'</option>' for g in groups)+'</select></label>'
    for key,de,en in fields:
        current=entities.get(key,'');options={'':t('Nicht zugeordnet','Not assigned')}
        for row in rows:
            eid=row.get('entity_id','');attrs=row.get('attributes') or {};unit=attrs.get('unit_of_measurement','')
            if key=='outside_temperature':valid=temperature_sensor(eid,row)
            elif key=='precipitation_probability':valid=eid.startswith('sensor.') and unit=='%'
            elif key=='precipitation':valid=eid.startswith('sensor.') and unit in ('mm','in','l/m²')
            elif key=='weather_forecast':valid=eid.startswith('weather.')
            else:valid=temperature_sensor(eid,row) or (key=='temperature' and eid.startswith('weather.'))
            if valid:options[eid]=str(attrs.get('friendly_name') or eid)+' · '+eid
        if current and current not in options:options[current]=current
        out+='<label>'+t(de,en)+'<select name="weather_'+key+'">'+''.join('<option value="'+e(k)+'"'+(' selected' if k==current else '')+'>'+e(v)+'</option>' for k,v in options.items())+'</select></label>'
    out+='<details><summary>'+t('Erweiterte Wetteroptionen','Advanced weather options')+'</summary><label><input type="checkbox" name="weather_fallback" value="1"'+(' checked' if fallback else '')+'> '+t('Bei Sensorausfall Wettertemperatur verwenden','Use weather temperature if sensor unavailable')+'</label></details><button type="submit">'+t('Speichern','Save')+'</button></form></section>'
    if not is_core():
        out=out.replace('</form></section>', '<button type="submit" name="weather_inherit" value="1">'+t('Master-Wetterzuordnung übernehmen','Use master weather mapping')+'</button></form></section>')
    if groups:out+='<script>(()=>{const el=document.getElementById("header-weather-group");if(!el)return;el.addEventListener("change",()=>{const fields=JSON.parse(el.dataset.map)[el.value];if(!fields)return;for(const [k,v] of Object.entries(fields)){if(k==="outside_temperature")continue;const select=el.form.elements.namedItem("weather_"+k);if(select&&Array.from(select.options).some(o=>o.value===v))select.value=v;}});})();</script>'
    return out
