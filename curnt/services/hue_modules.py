"""Master-owned, device/module scoped Hue output. No presentation election here."""
from pathlib import Path
from curnt.services import hue_bridge
from curnt.services.spotify_direct import DIRECT_ENTITY_ID
from curnt.module_sdk.config_store import load_module_configs

SOLID = {'solid_red':'ff0000','solid_yellow':'ffff00','solid_green':'00ff00','solid_blue':'0000ff','solid_white':'ffffff'}


def music_source(config):
    spotify=config.get('spotify',{})
    provider=spotify.get('provider','spotify')
    entity=DIRECT_ENTITY_ID if provider=='spotify_direct' else str(config.get('entities',{}).get('spotify_entity',''))
    source=str(spotify.get('source','')) if provider in ('spotify','spotify_direct') else ''
    return entity, '' if source.casefold()=='all' else source


def configure(private,device,module,*,enabled,group,lights,brightness,speed,only_on,restore):
    with hue_bridge.edit(private) as doc:
        outputs=doc.setdefault('outputs',{})
        if not enabled:
            if device in outputs and module in outputs[device]: outputs[device][module]['enabled']=False
            return
        if not doc['connection']: raise ValueError('Hue Bridge zuerst koppeln.')
        inventory=doc['inventory'].get(group)
        lights=list(dict.fromkeys(lights))
        if not inventory or not lights or not set(lights)<=set(inventory['lights']):
            raise ValueError('Hue-Raum und kompatible Leuchten auswählen.')
        if not 1<=brightness<=100 or not 0<=speed<=100: raise ValueError('Ungültige Helligkeit oder Geschwindigkeit.')
        if any(c.get('curnt_room') and c.get('enabled') and set(c.get('lights',[]))&set(lights) for c in doc['rooms'].values()):
            raise ValueError('Leuchten werden bereits durch die Albumcover-Beleuchtung eines Raums verwendet.')
        # Same device may use the same lights in different modules. No second priority.
        for other,modules in outputs.items():
            if other==device: continue
            if any(c.get('enabled') and set(c.get('lights',[]))&set(lights) for c in modules.values()):
                raise ValueError('Eine Leuchte kann nur einem stationären CURNT zugeordnet werden.')
        outputs.setdefault(device,{})[module]={'enabled':True,'group':group,'lights':lights,'brightness':brightness,
            'speed':speed if module=='spotify' else 0,'only_on':only_on,'restore':restore}


def migrate(private,targets):
    """Only a unique exact music-source match is safe to migrate automatically."""
    doc=hue_bridge.load(private)
    if doc.get('module_migration_done') or not doc['connection']: return
    with hue_bridge.edit(private) as doc:
        if doc.get('module_migration_done'): return
        outputs=doc.setdefault('outputs',{})
        matches={}
        for group,cfg in doc['rooms'].items():
            if not cfg.get('enabled') or cfg.get('curnt_room'): continue
            candidates=[t for t in targets if music_source(t.config)==(cfg.get('entity'),cfg.get('source',''))]
            # Exact match across *all* nodes, including unreachable nodes.
            if len(candidates)==1: matches.setdefault(candidates[0].device_id,[]).append((group,cfg))
        for device,choices in matches.items():
            if len(choices)!=1 or 'spotify' in outputs.get(device,{}): continue
            group,cfg=choices[0]
            if any(c.get('curnt_room') and c.get('enabled') and set(c.get('lights',[]))&set(cfg.get('lights',[])) for c in doc['rooms'].values()): continue
            if any(c.get('enabled') and set(c.get('lights',[]))&set(cfg.get('lights',[])) for d,mods in outputs.items() if d!=device for c in mods.values()): continue
            if group not in doc['inventory'] or not cfg.get('lights') or not set(cfg['lights'])<=set(doc['inventory'][group]['lights']): continue
            outputs.setdefault(device,{})['spotify']={k:cfg[k] for k in ('enabled','lights','brightness','speed','only_on','restore')}
            outputs[device]['spotify']['group']=group
        # Retain legacy configuration for explicit review and Core compatibility.
        doc['module_migration_done']=True


def active_outputs(doc,targets,kinds,registry,states):
    """Use only accepted presentation kinds supplied by the existing runtime."""
    result={}
    for t in targets:
        kind=kinds.get(t.device_id,'')
        module=kind.split(':',1)[1] if kind.startswith('custom_module:') else kind
        cfg=doc.get('outputs',{}).get(t.device_id,{}).get(module,{})
        if not cfg.get('enabled') or t.config.get('display_design',{}).get('mode')!='curnt': continue
        out={**cfg,'module':module}
        if kind=='spotify':
            entity,source=music_source(t.config)
            if not entity: continue
            out.update(entity=entity,source=source)
        elif kind.startswith('custom_module:'):
            from curnt.module_sdk.renderer import module_hue_effect
            manifest=registry.get_cached(module) if registry else None
            if manifest is None: continue
            effect=module_hue_effect(manifest,load_module_configs(t.config).get(module,{}),states)
            if effect not in SOLID: continue
            out.update(entity='',source='',color=SOLID[effect],speed=0)
        else: continue
        result[t.device_id]=out
    return result


def bind_runtime(app):
    worker=getattr(app.ha,'_hue_ambient',None)
    if worker is None: return
    def prepare(doc):
        if not app.preview and not doc.get('module_migration_done') and doc.get('connection'):
            migrate(worker.private,app._display_manager.targets(include_unreachable=True))
    def selected(doc):
        if app.preview: return {}
        targets=app._display_manager.targets()
        kinds=dict(app._multi_rendered_runtime_kinds)
        # Last accepted local logical frame; physical refresh gating stays local.
        local=app._display_manager.identity.device_id
        kinds[local]=getattr(app,'_hue_local_kind','')
        return active_outputs(doc,targets,kinds,app._custom_module_registry,app.ha.snapshot())
    worker.prepare_module_outputs=prepare
    worker.module_outputs=selected
    worker.room_outputs_allowed=lambda: not app.preview


def remove_output(private, *, device=None, module=None):
    if not (Path(private)/hue_bridge.CONFIG).exists(): return
    with hue_bridge.edit(private) as doc:
        outputs=doc.get('outputs',{})
        if device is not None: outputs.pop(device,None)
        if module is not None:
            for modules in outputs.values(): modules.pop(module,None)
