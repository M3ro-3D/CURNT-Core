"""Presentation-only print job labels; never change the actual file or job ID."""
import re
from decimal import Decimal

_EXT=re.compile(r'\.(?:bgcode|gcode|gco)$',re.I)
# PrusaSlicer-style explicit _0.4n_0.2mm_PLA_PRINTER_3m suffix.
# Match the entire tail and known material tokens. Never infer values from
# arbitrary model names, temperatures, or an unexplained numeric suffix.
_SUFFIX=re.compile(
    r'_(?P<nozzle>[0-9]+\.[0-9]+)n_(?P<layer>[0-9]+\.[0-9]+)mm_'
    r'(?P<material>PLA|PETG|ASA|ABS|TPU|TPE|PC|PA|PVA|HIPS|PP|PCTG|PVB|PET|PEEK)'
    r'_[A-Z][A-Z0-9-]*_(?:[0-9]+d)?(?:[0-9]+h)?[0-9]+m$',re.I)
_VERSION=re.compile(r'^(.*?)[ _]+[vV]([0-9]+(?:\.[0-9]+)*)(?:\s*\(([0-9]+)\))?$')

def describe(state):
    raw=next((v for k in ('job_name','name','file','filename')
              if isinstance(v:=state.get(k),str) and v.strip() and v.strip().lower()!='null'),None)
    if not raw:return {}
    stem=_EXT.sub('',raw)
    result={}
    if stem!=raw:
        match=_SUFFIX.search(stem)
        if match and match.start()>0:
            no,layer=match['nozzle'],match['layer']
            if Decimal('0.05')<=Decimal(no)<=Decimal('3') and Decimal('0.01')<=Decimal(layer)<=Decimal('2') and Decimal(layer)<=Decimal(no):
                stem=stem[:match.start()]
                result.update(nozzle_mm=no,layer_mm=layer,material=match['material'].upper())
        version=_VERSION.fullmatch(stem)
        if version:
            stem=version[1]
            result['version']=version[2]+(' ('+version[3]+')' if version[3] else '')
        stem=re.sub(r'\s+',' ',stem.replace('_',' ')).strip()
    result['title']=stem or raw
    # Actual provider-supplied filament information wins over filename hints.
    material=state.get('material')
    if isinstance(material,str) and material.strip() and material.strip().lower() not in ('–','-','unknown','unavailable','none','null'):
        result['material']=material.strip()
    return result
