"""Private, installation-specific trust for the Tufty-only HTTPS listener."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from http.server import ThreadingHTTPServer
import base64
import fcntl
import json
import ssl
import time
import logging
from urllib.parse import urlsplit
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
from curnt.atomic_io import atomic_write_text, atomic_write_json

PORT = 8443
IDENTITY = 'curnt-master.local'
# The private CA identifies a particular installation, not its changing LAN IP.
# All clients use this fixed TLS name with that installation's own trusted CA.
DEVICE_GET = frozenset('/api/tufty/'+p for p in (
    'music/sources','music/playlists','music/state','music/media','music/cover',
    'av/state','room/rooms','room/state','room/entity','room/reminders','print/printers','print/state','print/image','print/files','timer/state','power/state','presto/settings','update/check','update/file'))
DEVICE_POST = frozenset('/api/tufty/'+p for p in (
    'av/command','music/command','room/command','room/dock','room/reminders','print/prepare','print/confirm','timer/command','nfc/scan'))
BROWSER_GET = frozenset(('/api/tufty/nfc/last','/api/tufty/timer/speakers'))


# Renew only the server certificate. The installed CA is the trust anchor
# on each Tufty, and must never be silently replaced.
RENEW_BEFORE = timedelta(days=30)
LEAF_LIFETIME = timedelta(days=365)
CA_LIFETIME = timedelta(days=3650)


def _now():
    return datetime.now(timezone.utc)


def _date(cert, field):
    value = getattr(cert, field + '_utc', None)
    return value if value is not None else getattr(cert, field).replace(tzinfo=timezone.utc)


def _private(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode('ascii')


def _pem(cert):
    return cert.public_bytes(serialization.Encoding.PEM).decode('ascii')


def _builder(subject, issuer, pub, now, until):
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
            .public_key(pub).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(days=1)).not_valid_after(until))


def _leaf(ca, ca_key, now):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, IDENTITY)])
    until = min(now+LEAF_LIFETIME, _date(ca, 'not_valid_after'))
    if until <= now:
        raise ValueError('Tufty CA expired; explicit re-provisioning required')
    cert = (_builder(name, ca.subject, key.public_key(), now, until)
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(IDENTITY)]),False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False)
            .add_extension(x509.KeyUsage(True,False,True,False,False,False,False,None,None),critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),False)
            .sign(ca_key,hashes.SHA256()))
    return {'leaf':_pem(cert), 'key':_private(key)}


def validate_identity(data):
    # Validate a complete backup before any live configuration is replaced.
    from cryptography.hazmat.primitives.asymmetric import padding
    if not isinstance(data, dict) or set(data) != {'ca','ca_key','leaf','key'}:
        raise ValueError('Invalid Tufty TLS identity fields')
    ca = x509.load_pem_x509_certificate(data['ca'].encode('ascii'))
    leaf = x509.load_pem_x509_certificate(data['leaf'].encode('ascii'))
    ca_key = serialization.load_pem_private_key(data['ca_key'].encode('ascii'),None)
    key = serialization.load_pem_private_key(data['key'].encode('ascii'),None)
    for cert, private in ((ca,ca_key),(leaf,key)):
        if not isinstance(private,rsa.RSAPrivateKey) or private.key_size < 2048 or private.public_key().public_numbers()!=cert.public_key().public_numbers():
            raise ValueError('Tufty TLS key does not match certificate')
    if ca.subject!=ca.issuer or leaf.issuer!=ca.subject:
        raise ValueError('Invalid Tufty TLS issuer')
    ca_key.public_key().verify(ca.signature,ca.tbs_certificate_bytes,padding.PKCS1v15(),ca.signature_hash_algorithm)
    ca_key.public_key().verify(leaf.signature,leaf.tbs_certificate_bytes,padding.PKCS1v15(),leaf.signature_hash_algorithm)
    if (not ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        or leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        or leaf.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value != IDENTITY
        or IDENTITY not in leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
        or ExtendedKeyUsageOID.SERVER_AUTH not in leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value):
        raise ValueError('Invalid Tufty TLS certificate constraints')
    now = _now()
    if not _date(ca,'not_valid_before') <= now < _date(ca,'not_valid_after'):
        raise ValueError('Tufty CA not currently valid; check clock or re-provision explicitly')
    return ca,ca_key,leaf


def _directory(private_dir):
    directory=Path(private_dir)/'tufty_tls'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    directory.chmod(0o700)
    return directory


def _material_locked(directory):
    bundle=directory/'identity.json'
    now=_now()
    if now.year<2025:
        raise RuntimeError('Set the master clock before generating TLS certificates')
    if not bundle.exists():
        if any((directory/name).exists() for name in ('server.pem','server.key')):
            raise RuntimeError('Tufty TLS identity missing; restore or explicitly re-provision')
        ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'CURNT local Tufty CA')])
        ca=(_builder(name,name,ca_key.public_key(),now,now+CA_LIFETIME)
            .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
            .add_extension(x509.KeyUsage(False,False,False,False,False,True,True,None,None),critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),False)
            .sign(ca_key,hashes.SHA256()))
        data={'ca':_pem(ca),'ca_key':_private(ca_key),**_leaf(ca,ca_key,now)}
        atomic_write_json(bundle,data)
    data=json.loads(bundle.read_text())
    ca,ca_key,leaf=validate_identity(data)
    expiry=_date(leaf,'not_valid_after')
    if _date(ca,'not_valid_after')-now<=RENEW_BEFORE:
        logging.warning('Tufty CA expires within 30 days; explicit re-provisioning required')
    # Near the CA's own expiry, don't generate a new leaf every hour when
    # it already has the longest possible lifetime under this CA.
    if ((expiry-now<=RENEW_BEFORE and expiry<_date(ca,'not_valid_after'))
            or expiry<=now or _date(leaf,'not_valid_before')>now
            or expiry-now>LEAF_LIFETIME):
        data.update(_leaf(ca,ca_key,now))
        atomic_write_json(bundle,data)
    bundle.chmod(0o600)
    atomic_write_text(directory/'server.pem',data['leaf']+data['ca'])
    atomic_write_text(directory/'server.key',data['key'])
    return base64.b64encode(ca.public_bytes(serialization.Encoding.DER)).decode('ascii')


def material(private_dir):
    directory=_directory(private_dir)
    with (directory/'identity.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return directory,_material_locked(directory)


def restore_identity(private_dir,data):
    validate_identity(data)
    directory=_directory(private_dir)
    with (directory/'identity.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        atomic_write_json(directory/'identity.json',data)
        _material_locked(directory)


def context(private_dir):
    directory=_directory(private_dir)
    with (directory/'identity.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        _material_locked(directory)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(directory/'server.pem',directory/'server.key')
        return ctx


def allowed(handler, method):
    path=urlsplit(handler.path).path
    secure=isinstance(handler.connection,ssl.SSLSocket)
    if secure:
        from curnt.web_remote import ASSETS
        if method == 'GET' and path in ASSETS: return True
        if (method=='GET' and path in DEVICE_GET) or (method=='POST' and path in DEVICE_POST):
            return True
        handler.send_json({'error':'not_found'},404)
        return False
    if path.startswith('/api/tufty/'):
        if method=='GET' and path in BROWSER_GET: return True
        if method in ('GET','HEAD') and path.startswith('/api/tufty/timer/chime/'): return True
        handler.close_connection=True
        handler.send_json({'error':'https_required'},426)
        return False
    return True


class TuftyHTTPSServer(ThreadingHTTPServer):
    # Perform handshakes in worker threads, not on the accept loop.
    def __init__(self,address,handler,ctx,private_dir=None):
        self.tls_context=ctx
        self.private_dir=private_dir
        self._next_refresh=time.monotonic()+(3600 if ctx is not None else 0)
        self._identity_stamp=self._stamp()
        super().__init__(address,handler)
    def _stamp(self):
        if self.private_dir is None: return None
        try:
            stat=(Path(self.private_dir)/'tufty_tls'/'identity.json').stat()
            return (stat.st_ino,stat.st_mtime_ns)
        except OSError:
            return None

    def service_actions(self):
        if self.private_dir is None: return
        now=time.monotonic()
        if now<self._next_refresh and self._stamp()==self._identity_stamp: return
        try:
            fresh=context(self.private_dir)
            self.tls_context=fresh
            self._identity_stamp=self._stamp()
            self._next_refresh=now+3600
        except Exception:
            # Keep the last valid context; no HTTP fallback or CA replacement.
            logging.exception('Tufty TLS renewal/reload failed')
            self._identity_stamp=self._stamp()
            self._next_refresh=now+60

    def process_request_thread(self,request,address):
        try:
            request.settimeout(15)
            ctx=self.tls_context
            if ctx is None:
                self.shutdown_request(request)
                return
            secure=ctx.wrap_socket(request,server_side=True)
        except (OSError,ssl.SSLError):
            self.shutdown_request(request)
            return
        secure.settimeout(45)
        super().process_request_thread(secure,address)
