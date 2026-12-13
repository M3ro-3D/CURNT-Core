"""Local Hue v2 transport. TLS CA material and transport from the hardware-tested
CURNT Hue test v2 (Hue Bridge Pro). No cloud, no insecure TLS fallback.
"""
import http.client
import ipaddress
import json
import re
import socket
import ssl

CA = '''-----BEGIN CERTIFICATE-----
MIICMjCCAdigAwIBAgIUO7FSLbaxikuXAljzVaurLXWmFw4wCgYIKoZIzj0EAwIw
OTELMAkGA1UEBhMCTkwxFDASBgNVBAoMC1BoaWxpcHMgSHVlMRQwEgYDVQQDDAty
b290LWJyaWRnZTAiGA8yMDE3MDEwMTAwMDAwMFoYDzIwMzgwMTE5MDMxNDA3WjA5
MQswCQYDVQQGEwJOTDEUMBIGA1UECgwLUGhpbGlwcyBIdWUxFDASBgNVBAMMC3Jv
b3QtYnJpZGdlMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEjNw2tx2AplOf9x86
aTdvEcL1FU65QDxziKvBpW9XXSIcibAeQiKxegpq8Exbr9v6LBnYbna2VcaK0G22
jOKkTqOBuTCBtjAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBhjAdBgNV
HQ4EFgQUZ2ONTFrDT6o8ItRnKfqWKnHFGmQwdAYDVR0jBG0wa4AUZ2ONTFrDT6o8
ItRnKfqWKnHFGmShPaQ7MDkxCzAJBgNVBAYTAk5MMRQwEgYDVQQKDAtQaGlsaXBz
IEh1ZTEUMBIGA1UEAwwLcm9vdC1icmlkZ2WCFDuxUi22sYpLlwJY81Wrqy11phcO
MAoGCCqGSM49BAMCA0gAMEUCIEBYYEOsa07TH7E5MJnGw557lVkORgit2Rm1h3B2
sFgDAiEA1Fj/C3AN5psFMjo0//mrQebo0eKd3aWRx+pQY08mk48=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIBzDCCAXOgAwIBAgICEAAwCgYIKoZIzj0EAwIwPDELMAkGA1UEBhMCTkwxFDAS
BgNVBAoMC1NpZ25pZnkgSHVlMRcwFQYDVQQDDA5IdWUgUm9vdCBDQSAwMTAgFw0y
NTAyMjUwMDAwMDBaGA8yMDUwMTIzMTIzNTk1OVowPDELMAkGA1UEBhMCTkwxFDAS
BgNVBAoMC1NpZ25pZnkgSHVlMRcwFQYDVQQDDA5IdWUgUm9vdCBDQSAwMTBZMBMG
ByqGSM49AgEGCCqGSM49AwEHA0IABFfOO0jfSAUXGQ9kjEDzyBrcMQ3ItyA5krE+
cyvb1Y3xFti7KlAad8UOnAx0FBLn7HZrlmIwm1QnX0fK3LPM13mjYzBhMB0GA1Ud
DgQWBBTF1pSpsCASX/z0VHLigxU2CAaqoTAfBgNVHSMEGDAWgBTF1pSpsCASX/z0
VHLigxU2CAaqoTAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBBjAKBggq
hkjOPQQDAgNHADBEAiAk7duT+IHbOGO4UUuGLAEpyYejGZK9Z7V9oSfnvuQ5BQIg
IYSgwwxHXm73/JgcU9lAM6c8Bmu3UE3kBIUwBs1qXFw=
-----END CERTIFICATE-----'''
BASE = '/clip/v2/resource/'

def context(check_name=True):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cadata=CA)
    ctx.check_hostname = check_name
    return ctx


def local_ip(value):
    ip = ipaddress.ip_address(value.strip())
    if ip.version != 4 or not any(ip in ipaddress.ip_network(net) for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('Bitte eine lokale IPv4-Adresse der Bridge eingeben.')
    return str(ip)


def bridge_identity(ip):
    # First contact: verify the Hue CA chain before reading the public CN.
    # No application key or pairing request is sent on this discovery socket.
    with socket.create_connection((ip,443), timeout=5) as raw:
        with context(False).wrap_socket(raw, server_hostname=ip) as tls:
            cert = tls.getpeercert()
            cn = next((v for group in cert.get('subject',()) for k,v in group if k=='commonName'), '')
    if not re.fullmatch(r'[0-9a-fA-F]{16}',cn):
        raise ValueError('Unerwartete Bridge-ID im geprüften Zertifikat.')
    return cn


class HueConnection(http.client.HTTPSConnection):
    def __init__(self, ip, identity):
        super().__init__(identity, 443, timeout=7, context=context())
        self.ip = local_ip(ip)
    def connect(self):
        raw = socket.create_connection((self.ip,443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close(); raise


class Hue:
    def __init__(self, config):
        self.config = config
    def request(self, method, path, body=None, pair=False):
        conn = HueConnection(self.config['ip'], self.config['id'])
        headers = {'Accept':'application/json','Content-Type':'application/json'}
        if not pair:
            headers['hue-application-key'] = self.config['key']
        try:
            conn.request(method,path,body=json.dumps(body) if body is not None else None,headers=headers)
            res = conn.getresponse(); raw = res.read(4*1024*1024+1)
            if len(raw)>4*1024*1024: raise RuntimeError('Hue-Antwort zu groß')
            if not 200 <= res.status < 300:
                raise RuntimeError(f'Hue HTTP {res.status} ({method} {path})')
            doc = json.loads(raw)
            if pair: return doc
            if not isinstance(doc,dict) or doc.get('errors') or not isinstance(doc.get('data'),list):
                errors = [str(x.get('description','API-Fehler')) for x in doc.get('errors',[]) if isinstance(x,dict)] if isinstance(doc,dict) else []
                raise RuntimeError(f'Hue API {method} {path}: '+('; '.join(errors) or 'ungültige Antwort'))
            return doc['data']
        finally:
            conn.close()
    def get(self, kind, rid=None):
        return self.request('GET',BASE+kind+('/'+rid if rid else ''))
    def create(self, kind, body):
        data = self.request('POST',BASE+kind,body)
        ids = [x['rid'] for x in data if x.get('rtype')==kind and x.get('rid')]
        if len(ids)!=1: raise RuntimeError(f'Keine eindeutige ID für {kind} erhalten.')
        return ids[0]
    def put(self, kind, rid, body):
        return self.request('PUT',BASE+kind+'/'+rid,body)
    def delete(self, kind, rid):
        return self.request('DELETE',BASE+kind+'/'+rid)


def xy(hexcolor):
    rgb = [int(hexcolor[i:i+2],16)/255 for i in (0,2,4)]
    r,g,b = [v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in rgb]
    # Philips Hue Wide RGB D65 conversion. Hue handles per-light gamut clipping.
    X = .664511*r+.154324*g+.162028*b
    Y = .283881*r+.668433*g+.047685*b
    Z = .000088*r+.072310*g+.986039*b
    total=X+Y+Z
    if total<=0: raise ValueError('Schwarz hat keine Farbkoordinate.')
    return {'x':round(X/total,6),'y':round(Y/total,6)}


