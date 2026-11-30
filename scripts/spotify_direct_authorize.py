#!/usr/bin/env python3
"""One-time Spotify PKCE authorization on the CURNT Master (CLI alternative).

Run with the same OS user that owns the private CURNT token store.
The registered redirect URI must match SPOTIFY_REDIRECT_URI exactly.
"""
import os
import secrets
import sys
import time
from urllib.parse import urlparse, parse_qs
from curnt.services.spotify_direct import authorization_url, exchange_code, save_authorization, TOKEN_PATH


def main():
    client_id=os.environ.get('SPOTIFY_CLIENT_ID','').strip()
    redirect=os.environ.get('SPOTIFY_REDIRECT_URI','').strip()
    if not client_id or not redirect:
        sys.exit('Set SPOTIFY_CLIENT_ID and SPOTIFY_REDIRECT_URI first')
    verifier=secrets.token_urlsafe(64)
    state=secrets.token_urlsafe(24)
    print('Open in browser:\n'+authorization_url(client_id,redirect,state,verifier))
    result=input('Paste complete redirected URL: ').strip()
    parsed=urlparse(result)
    if (parsed.scheme,parsed.netloc,parsed.path)!=(urlparse(redirect).scheme,urlparse(redirect).netloc,urlparse(redirect).path):
        sys.exit('Redirect URI mismatch')
    query=parse_qs(parsed.query)
    if query.get('state')!=[state] or not query.get('code'):
        sys.exit('OAuth state mismatch or authorization denied')
    tokens=exchange_code(client_id,redirect,query['code'][0],verifier)
    if not tokens.get('access_token') or not tokens.get('refresh_token'):
        sys.exit('Spotify did not return required tokens')
    tokens['expires_at']=time.time()+int(tokens['expires_in'])
    tokens['client_id']=client_id
    tokens['redirect_uri']=redirect
    save_authorization(tokens,TOKEN_PATH)
    print('Spotify token saved to private file; do not share it.')

if __name__=='__main__': main()
