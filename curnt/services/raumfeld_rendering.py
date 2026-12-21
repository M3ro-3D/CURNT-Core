"""Use native Raumfeld zone RenderingControl only when its SCPD advertises it.

Fallback is chosen before any write, never after an uncertain command.
"""
from urllib.parse import urljoin,urlsplit
from curnt.services import tufty_timer_audio as audio
from curnt.services.raumfeld_radio import xml

PREFIX='urn:schemas-upnp-org:service:RenderingControl:'

class ZoneRendering:
    def __init__(self,location,udn):
        self.location=audio.validate_location(location)
        root=xml(audio._safe_open(self.location,timeout=2))
        matches=[d for d in root.iter() if d.tag.rsplit('}',1)[-1]=='device' and
                 (d.findtext('{*}UDN') or '').casefold()==udn.casefold()]
        if len(matches)!=1:raise ValueError('Raumfeld zone identity changed')
        d=matches[0]
        manufacturer=(d.findtext('{*}manufacturer') or root.findtext('.//{*}manufacturer') or '').lower()
        if not any(x in manufacturer for x in ('raumfeld','teufel')):raise ValueError('Not a Raumfeld zone')
        services=[n for n in d.findall('./{*}serviceList/{*}service') if (n.findtext('{*}serviceType') or '').startswith(PREFIX)]
        if len(services)!=1:raise ValueError('Zone RenderingControl unavailable')
        svc=services[0]
        self.kind=svc.findtext('{*}serviceType')
        def address(tag):
            path=svc.findtext('{*}'+tag)
            if not path:raise ValueError('Zone RenderingControl incomplete')
            value=audio.validate_location(urljoin(self.location,path))
            if urlsplit(value).netloc!=urlsplit(self.location).netloc:raise ValueError('Unsafe zone endpoint')
            return value
        self.control=address('controlURL')
        scpd=xml(audio._safe_open(address('SCPDURL'),timeout=2))
        self.actions={}
        for action in scpd.findall('./{*}actionList/{*}action'):
            name=action.findtext('{*}name')
            if name:
                self.actions[name]=tuple(arg.findtext('{*}name') for arg in action.findall('./{*}argumentList/{*}argument') if arg.findtext('{*}direction')=='in')
    def supports(self,action,room=False,value=False):
        args=self.actions.get(action)
        required={'InstanceID'}|({'Room'} if room else set())|({'DesiredVolume'} if value else set())
        return args is not None and required<=set(args)<=required|{'Channel'}
    def volume(self,room=None,value=None):
        action=('Get' if value is None else 'Set')+('RoomVolume' if room else 'Volume')
        if not self.supports(action,bool(room),value is not None):raise ValueError('Unsupported native volume')
        if value is not None and (type(value) is not int or not 0<=value<=100):raise ValueError('Invalid volume')
        args={'InstanceID':0,'Channel':'Master','Room':room,'DesiredVolume':value}
        response=audio.soap(self.control,self.kind,action,tuple((k,args[k]) for k in self.actions[action]))
        if value is not None:return value
        observed=int(response['CurrentVolume'])
        if not 0<=observed<=100:raise ValueError('Invalid native volume response')
        return observed
