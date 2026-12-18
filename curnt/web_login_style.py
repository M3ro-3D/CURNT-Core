"""One shared visual login contract; management and Remote authentication stay separate."""
from base64 import b64encode
from pathlib import Path
from curnt.web_setup_assets import SORA_CSS
from curnt.version import VERSION

LOGIN_CSS = """
.curnt-login{font-family:Sora,system-ui,sans-serif;background:#f7f7f3;color:#0c0c0b;margin:0;min-height:100vh;min-height:100dvh;display:flex;flex-direction:column;line-height:1.45}
.curnt-login .login-main{width:min(100%,468px);max-width:468px;box-sizing:border-box;margin:12vh auto 0;padding:24px}
.curnt-login .login-section{background:transparent;border:0;padding:22px 0;margin:0}
.curnt-login label{display:block;font-weight:600;margin:14px 0;font-size:inherit;color:#0c0c0b}
.curnt-login input:not([type=checkbox]){width:100%;box-sizing:border-box;padding:11px;margin-top:6px;border:1px solid #8e8e87;border-radius:0;background:white;color:#0c0c0b;font:inherit}
.curnt-login .login-submit{padding:11px 18px;background:#0c0c0b;color:white;border:1px solid #0c0c0b;border-radius:0;font-weight:700;font:inherit;cursor:pointer}
.curnt-login .login-submit:disabled{opacity:.55;cursor:wait}
.curnt-login .message{border:1px solid #0c0c0b;padding:10px;background:white}
.curnt-login .login-logo{font-size:54px;font-weight:800;letter-spacing:.035em;margin:0 0 28px;line-height:1.15;color:#0c0c0b;text-align:left}
.curnt-login .login-logo.remote-logo{font-size:clamp(28px,7vw,46px);white-space:nowrap;letter-spacing:.015em}
.curnt-login .m3ro-signature{margin:auto auto 0;padding:24px 0;display:flex;flex-direction:column;align-items:center;gap:2px;max-width:100%;width:auto}
.curnt-login .m3ro-signature img{width:64px;height:auto;display:block}
.curnt-login .m3ro-version{font-size:12px;color:#888}
.curnt-login .login-remember{display:flex;align-items:center;gap:9px;font-weight:400;font-size:14px}
.curnt-login .login-remember input{width:16px;height:16px;margin:0;accent-color:#0c0c0b}
.curnt-login .login-note{font-size:12px;color:#66665f;margin:15px 0 0;max-width:390px}
.curnt-login .login-error{font-size:13px;color:#934343;margin:12px 0 0}
.curnt-login .login-error:empty{display:none}
.curnt-login input:focus-visible,.curnt-login button:focus-visible{outline:2px solid #0c0c0b;outline-offset:3px}
@media(max-width:480px){.curnt-login .login-main{margin:clamp(18px,7vh,64px) auto 0}}
"""


def css(remote=False):
    return (SORA_CSS.replace('/assets/fonts/','/remote/fonts/') if remote else SORA_CSS)+LOGIN_CSS


def section(form, *, remote=False, note=''):
    name='CURNT.REMOTE' if remote else 'CURNT.'
    cls='login-logo remote-logo' if remote else 'login-logo'
    return f'<section class="login-section"><h1 class="{cls}">{name}</h1>{note}{form}</section>'


def signature(remote=False):
    from curnt.edition import is_core
    logo=b64encode((Path(__file__).resolve().parents[1]/'assets/m3ro-gray.png').read_bytes()).decode('ascii')
    edition=' Core' if is_core() else ''
    return f'<footer class="m3ro-signature"><img src="data:image/png;base64,{logo}" alt="M3ro"><span class="m3ro-version">Version {VERSION}{edition}</span></footer>'


def remote_panel():
    # Separate, cookie-backed Web Remote login. Never post credentials to the admin form.
    form=('<form id="pair" method="post" action="/remote/login">'
          '<label>Benutzername<input id="username" name="username" autocomplete="username" required maxlength="64"></label>'
          '<label>Passwort<input id="password" name="password" type="password" autocomplete="current-password" required maxlength="256"></label>'
          '<label class="login-remember"><input id="remember" type="checkbox"> Angemeldet bleiben</label>'
          '<button class="login-submit" type="submit">Anmelden</button></form>'
          '<p id="pairError" role="alert" class="login-error"></p>'
          '<p id="transportWarning" class="login-note" hidden>Unverschlüsselte Verbindung. Nur im vertrauenswürdigen Heimnetz verwenden.</p>')
    return '<div id="connection" class="curnt-login"><main class="login-main">'+section(form,remote=True)+'</main>'+signature(remote=True)+'</div>'
