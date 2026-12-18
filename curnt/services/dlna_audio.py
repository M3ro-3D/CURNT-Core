"""Opt-in generic LAN UPnP renderer discovery and read-only Frontier probe.
Separate from the native Raumfeld backend. No protocol-specific grouping.
"""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import re
import socket
import time
import threading
import urllib.parse as u
import urllib.request as req
import xml.etree.ElementTree as ET
from pathlib import Path

FILE = 'dlna_audio_outputs.json'
KINDS = ('AVTransport', 'RenderingControl', 'ConnectionManager')
_CACHE_LOCK=threading.RLock()


def location(value):
    p = u.urlsplit(value)
    if p.scheme != 'http' or p.username or p.password or p.fragment or not p.hostname:
        raise ValueError('Invalid local device URL')
    ip = ipaddress.ip_address(p.hostname)
    if ip.version != 4 or not any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('Only private LAN IPv4 addresses allowed')
    if p.port == 0 or len(value)>300:raise ValueError('Invalid device port or URL length')
    return u.urlunsplit(('http',f'{ip}:{p.port or 80}',p.path or '/',p.query,''))


class NoRedirect(req.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('Device redirects not allowed')


def safe_open(url,*,data=None,headers=None,timeout=2):
    url=location(url)
    opener=req.build_opener(req.ProxyHandler({}),NoRedirect())
    with opener.open(req.Request(url,data=data,headers=headers or {}),timeout=timeout) as response:
        return response.read(128*1024+1)


def xml(raw):
    if len(raw)>128*1024 or b'<!' in raw:
        raise ValueError('Unsafe device XML')
    return ET.fromstring(raw)


def description(url):
    url=location(url); root=xml(safe_open(url,timeout=2))
    devices=[d for d in root.iter() if d.tag.rsplit('}',1)[-1]=='device' and re.fullmatch(r'urn:schemas-upnp-org:device:MediaRenderer:[1-9][0-9]*',d.findtext('{*}deviceType') or '')]
    if len(devices)!=1:raise ValueError('No unique MediaRenderer')
    d=devices[0]; name=(d.findtext('{*}friendlyName') or '').strip(); manufacturer=(d.findtext('{*}manufacturer') or '').strip()
    model=(d.findtext('{*}modelName') or '').strip(); udn=(d.findtext('{*}UDN') or '').strip()
    if not name or len(name)>100 or ',' in name or any(ord(c)<32 for c in name) or not udn or len(udn)>200:
        raise ValueError('Invalid renderer identity')
    # Exclude existing native product family, including logical zone renderers.
    if any(w in (name+' '+manufacturer+' '+model).lower() for w in ('raumfeld','teufel')):
        raise ValueError('Native Raumfeld path reserved')
    services={}
    for node in d.findall('./{*}serviceList/{*}service'):
        kind=node.findtext('{*}serviceType') or ''
        match=re.fullmatch(r'urn:schemas-upnp-org:service:(AVTransport|RenderingControl|ConnectionManager):[1-9][0-9]*',kind)
        if not match:continue
        control=location(u.urljoin(url,node.findtext('{*}controlURL') or ''))
        if u.urlsplit(control).netloc!=u.urlsplit(url).netloc:raise ValueError('Control origin differs from renderer')
        services[match[1]]=(control,kind)
    if 'AVTransport' not in services:raise ValueError('AVTransport unavailable')
    return {'name':name,'location':url,'udn':udn,'manufacturer':manufacturer[:100],'model':model[:100],'services':services,'source':'dlna','mode':'radio'}


def call(device,service,action,params=()):
    control,kind=device['services'][service]
    envelope=ET.Element('{http://schemas.xmlsoap.org/soap/envelope/}Envelope')
    body=ET.SubElement(envelope,'{http://schemas.xmlsoap.org/soap/envelope/}Body')
    call_node=ET.SubElement(body,'{'+kind+'}'+action)
    for key,value in params:ET.SubElement(call_node,key).text=str(value)
    raw=safe_open(control,data=ET.tostring(envelope,encoding='utf-8',xml_declaration=True),headers={'Content-Type':'text/xml; charset="utf-8"','SOAPAction':'"'+kind+'#'+action+'"'},timeout=3)
    root=xml(raw)
    if any(n.tag.rsplit('}',1)[-1]=='Fault' for n in root.iter()):raise RuntimeError('DLNA command rejected')
    return {n.tag.rsplit('}',1)[-1]:(n.text or '') for n in root.iter()}


def discover(timeout=2, udn=None):
    message=('M-SEARCH * HTTP/1.1\r\nHOST:239.255.255.250:1900\r\nMAN:"ssdp:discover"\r\nMX:1\r\nST:urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n').encode()
    if udn and (len(udn)>200 or any(ord(c)<33 for c in udn)):return []
    if udn:message=message.replace(b'urn:schemas-upnp-org:device:MediaRenderer:1',udn.encode('utf-8'))
    urls=set()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.settimeout(.18);sock.sendto(message,('239.255.255.250',1900));end=time.monotonic()+timeout
        while time.monotonic()<end and len(urls)<16:
            try:raw,addr=sock.recvfrom(8192)
            except socket.timeout:continue
            lines=raw.decode('latin-1').splitlines()
            if udn and not any(k.lower()=='usn' and v.strip().split('::')[0]==udn for k,_,v in (line.partition(':') for line in lines)):continue
            for line in lines:
                k,_,v=line.partition(':')
                if k.lower()=='location':
                    try:
                        loc=location(v.strip())
                        if u.urlsplit(loc).hostname==addr[0]:urls.add(loc)
                    except (ValueError,TypeError):pass
    def probe(url):
        try:return description(url)
        except (ValueError,OSError,ET.ParseError,RuntimeError):return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        found=[x for x in pool.map(probe,sorted(urls)) if x]
    # Ambiguous advertised identities are not selectable.
    return [dict((k,v) for k,v in x.items() if k!='services') for x in found if (not udn or x['udn']==udn) and sum(y['udn']==x['udn'] for y in found)==1]


def cached(path):
    try: data=json.loads((Path(path)/FILE).read_text())
    except (OSError,ValueError):return []
    if not isinstance(data,list):return []
    out=[]
    for item in data[:16]:
        try:
            if not isinstance(item,dict) or not isinstance(item.get('name'),str) or not item['name'] or len(item['name'])>100 or not isinstance(item.get('udn'),str) or not item['udn']:continue
            out.append({'name':item['name'],'udn':item['udn'],'location':location(item['location']),'source':'dlna','mode':'radio'})
        except (ValueError,KeyError,TypeError):pass
    return out


def refresh(path):
    from curnt.atomic_io import atomic_write_json
    found=discover()
    with _CACHE_LOCK:atomic_write_json(Path(path)/FILE,found,mode=0o600)
    return found


def targets(path):
    from curnt.services import raumfeld_radio as native, radio_browser as rb
    from curnt.services import badgeware, speaker_power
    records=cached(path)
    reserved=set(native.known_rooms(path))|set(rb.output_targets(path))
    outputs={x['name']:x for x in records if x['name'] not in reserved and sum(y['name']==x['name'] for y in records)==1}
    doc=badgeware.load(Path(path)/'tufty_music.json')
    for g in (doc.get('logical_speakers') or {}).values():
        room=(g.get('routes') or {}).get('radio_browser') if isinstance(g,dict) else None
        binding=speaker_power.configured(doc,room) if room else None
        if not binding:continue
        record=binding[1]['dlna']
        # Never route a configured name to a different UDN, including a provider collision.
        matches=[r for r in records if r['udn']==record['udn']]
        conflicts=[r for r in records if r['name']==room and r['udn']!=record['udn']]
        if room in reserved or conflicts or len(matches)>1:
            outputs.pop(room,None);continue
        if matches:
            outputs[room]={**matches[0],'name':room}
            if matches[0]['name']!=room:outputs.pop(matches[0]['name'],None)
        else:
            outputs[room]={**record,'source':'dlna','mode':'radio','retained':True}
    return outputs


def remember(path,record):
    from curnt.atomic_io import atomic_write_json
    with _CACHE_LOCK:
        others=[r for r in cached(path) if r['udn']!=record['udn']]
        atomic_write_json(Path(path)/FILE,[{k:v for k,v in record.items() if k!='services'},*others][:16],mode=0o600)


def device(record):
    live=description(record['location'])
    if live['udn']!=record['udn']:raise ValueError('Renderer identity changed; rescan')
    return live


def fs_probe(ip,pin):
    """Read only, without creating a session or changing the active UNDOK mode."""
    base=location(f'http://{ip}:80/')
    if not re.fullmatch(r'[0-9]{4}',pin):raise ValueError('Four digit network PIN required')
    nodes=('netRemote.sys.info.friendlyName','netRemote.sys.info.version','netRemote.sys.mode','netRemote.sys.power','netRemote.sys.audio.volume','netRemote.sys.caps.volumeSteps','netRemote.play.status','netRemote.play.info.name','netRemote.play.info.artist','netRemote.play.info.album','netRemote.multiroom.device.serverStatus','netRemote.multiroom.device.clientStatus')
    result={}
    for node in nodes:
        try:
            raw=safe_open(base+'fsapi/GET/'+node+'?'+u.urlencode({'pin':pin}),timeout=1.5)
            root=xml(raw); status=root.findtext('.//{*}status');value=root.find('.//{*}value')
            result[node]={'status':status,'value':''.join(value.itertext()).strip()[:300] if value is not None else None}
        except (OSError,ValueError,ET.ParseError):
            result[node]={'status':'unavailable'}
            if node==nodes[0]:break
    return result



def report_device(record):
    d=description(record['location']);result={k:v for k,v in d.items() if k!='services'}
    result['services']=list(d['services'])
    for service,action,params,fields in (
        ('ConnectionManager','GetProtocolInfo',(),('Sink',)),
        ('AVTransport','GetTransportInfo',(('InstanceID',0),),('CurrentTransportState','CurrentTransportStatus')),
        ('RenderingControl','GetVolume',(('InstanceID',0),('Channel','Master')),('CurrentVolume',)),
    ):
        if service not in d['services']:continue
        try:
            response=call(d,service,action,params)
            result[action]={key:response.get(key) for key in fields}
        except (OSError,ValueError,RuntimeError,ET.ParseError):result[action]={'status':'unavailable'}
    return result


def main():
    import argparse,getpass
    parser=argparse.ArgumentParser(description='CURNT read-only DLNA / Frontier Silicon compatibility probe')
    parser.add_argument('--ip',help='Device IPv4 address for an optional FSAPI probe')
    parser.add_argument('--location',help='Known local DLNA description URL instead of SSDP scan')
    parser.add_argument('--fsapi',action='store_true',help='Probe FSAPI using a PIN entered locally; no session creation')
    args=parser.parse_args()
    if args.ip:location('http://'+args.ip+':80/')
    if args.fsapi and not args.ip:parser.error('--fsapi requires --ip')
    records=[{'location':location(args.location)}] if args.location else discover()
    if args.ip:records=[r for r in records if u.urlsplit(r['location']).hostname==args.ip]
    report={'dlna':[]}
    for record in records:
        try:report['dlna'].append(report_device(record))
        except (OSError,ValueError,RuntimeError,ET.ParseError):report['dlna'].append({'location':record['location'],'status':'unavailable'})
    if args.fsapi:report['frontier_silicon']=fs_probe(args.ip,getpass.getpass('Network PIN (often 1234): '))
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=='__main__':main()
