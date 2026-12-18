#!/usr/bin/env python3
"""Create a local pairing QR from an exported CURNT configuration. Keep it private."""
import argparse, os, re
from pathlib import Path
import qrcode

def payload(text):
    fields={}
    for key in ('SERVER_URL','API_TOKEN','TLS_CA_DER_B64'):
        match=re.search(r"(?m)^\s*"+key+r"\s*=\s*(['\"])([^'\"\r\n]*)\1\s*$",text)
        if not match:raise ValueError('Missing '+key)
        fields[key]=match.group(2)
    if not re.fullmatch(r'https://[A-Za-z0-9.-]+:8443',fields['SERVER_URL']):raise ValueError('Invalid master URL')
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,256}',fields['API_TOKEN']):raise ValueError('Invalid token')
    if not re.fullmatch(r'[A-Za-z0-9+/=]+',fields['TLS_CA_DER_B64']):raise ValueError('Invalid CA')
    return ''.join(f'{k} = "{v}"\n' for k,v in fields.items())

# QR alphanumeric mode uses fewer bits than arbitrary text. Retain all trust
# material and the device token; the v2 envelope only changes the encoding.
ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:'
def compact_payload(text):
    import zlib
    raw = zlib.compress(payload(text).encode('utf-8'), 9)
    result = []
    for i in range(0, len(raw), 2):
        n = raw[i] if i+1 == len(raw) else raw[i]*256 + raw[i+1]
        result.extend((ALPHABET[n%45], ALPHABET[n//45%45]))
        if i+1 < len(raw): result.append(ALPHABET[n//2025])
    return 'CURNT2:' + ''.join(result)

def pairing_image(text):
    encoded=compact_payload(text)
    qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=6,border=4)
    qr.add_data(encoded,optimize=0)
    try:qr.make(fit=True)
    except qrcode.exceptions.DataOverflowError:raise ValueError('Compact pairing code too large') from None
    return qr

def main():
    p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('output');a=p.parse_args()
    text=Path(a.config).read_text(encoding='utf-8')
    if len(text)>65536:raise ValueError('Configuration too large')
    qr=pairing_image(text)
    image=qr.make_image(fill_color='black',back_color='white')
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as out:image.save(out,format='PNG')
    print('QR created locally. Treat it as a password; delete after pairing.')
if __name__=='__main__':main()
