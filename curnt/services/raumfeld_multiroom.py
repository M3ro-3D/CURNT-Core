"""Capability-driven room membership for Raumfeld's comma-separated Spotify source names.
Logical room names never replace the actual provider address for writes.
"""
import json
from pathlib import Path
import os

KEY = 'raumfeld_multiroom'

def path_for(private_dir=None):
    root = Path(private_dir) if private_dir is not None else Path(os.environ.get('CURNT_PRIVATE_CONFIG','/opt/curnt/private/config.toml')).parent
    return root / 'tufty_music.json'

def enabled(private_dir=None):
    """Use local discovery evidence, not a user permission or a network probe."""
    from curnt.services import silk_discovery, tufty_timer_audio
    root=path_for(private_dir).parent
    if root.parent.name=='spotify-accounts':root=root.parent.parent
    snapshot=silk_discovery.read(root)
    return bool((snapshot.get('raumfeld_topology') or {}).get('rooms') or
                any(d.get('kind')=='raumfeld' for d in snapshot.get('devices',[]) if isinstance(d,dict)) or
                tufty_timer_audio.cached_speakers(root))

def migrate(private_dir):
    """Remove obsolete permission; preserve independent radio preference."""
    from curnt.services import badgeware
    from curnt.atomic_io import atomic_write_json
    path=path_for(private_dir)
    if KEY not in badgeware.load(path):return
    with badgeware.locked(path) as doc:
        if KEY in doc:
            doc.pop(KEY)
            atomic_write_json(path,doc,mode=0o600)

def save(private_dir, value):
    # Compatibility for older open forms: never restore the obsolete key.
    if type(value) is not bool:raise ValueError('Invalid multiroom setting')
    migrate(private_dir)

def members(source):
    if not isinstance(source,str) or ',' not in source:return ()
    parts=tuple(part.strip() for part in source.split(','))
    # Malformed groups and duplicate member names are not safe to infer.
    return parts if all(parts) and len(parts)==len(set(parts)) else ()

def matches(actual,target,active=False):
    if not isinstance(actual,str) or not isinstance(target,str) or not target:return False
    return actual==target or (active and target in members(actual))

def resolve(target, sources, current=None, active=False):
    """Keep the active group if it includes target; otherwise exact or unique group.
    Ambiguous names fail closed. Return the actual advertised source string.
    """
    if not isinstance(target,str) or not target:return None
    sources=tuple(dict.fromkeys(s for s in sources if isinstance(s,str) and s))
    if active and current in sources and matches(current,target,True):return current
    if target in sources:return target
    if active:
        found=[s for s in sources if matches(s,target,True)]
        if len(found)==1:return found[0]
    return None

def project(state,target,active=False):
    """Existing client contract uses a logical target; retain actual group separately."""
    if not active or not target:return state
    actual=state.get('source');sources=state.get('sources') or []
    match=matches(actual,target,True)
    result=dict(state)
    if match and actual!=target:
        result['actual_source']=actual;result['source']=target
    if (match or resolve(target,sources,actual,True)) and target not in sources:
        result['sources']=[*sources,target]
    return result
