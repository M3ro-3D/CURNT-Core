"""A self-contained update page that remains visible while the master is offline."""
import json
import html


def render_update(request: str, language: str = "de") -> str:
    en = language == "en"
    labels = ({
        "queued": "Preparing update …", "downloading": "Downloading update …",
        "installing": "Installing update …", "rebooting": "CURNT is restarting …",
        "starting": "Waiting for CURNT services …", "complete": "Update complete",
        "current": "CURNT is already up to date", "error": "Update could not be completed.",
        "offline": "CURNT is temporarily unavailable …",
        "slow": "This is taking longer than expected. Checking continues. Do not disconnect power.",
        "info": "Please leave this page open. CURNT will reconnect automatically.",
        "failed": "See the system page or the update journal for details.",
        "back": "Back to System",
    } if en else {
        "queued": "Update wird vorbereitet …", "downloading": "Update wird heruntergeladen …",
        "installing": "Update wird installiert …", "rebooting": "CURNT startet neu …",
        "starting": "CURNT-Dienste werden gestartet …", "complete": "Update abgeschlossen",
        "current": "CURNT ist bereits aktuell", "error": "Update konnte nicht abgeschlossen werden.",
        "offline": "CURNT ist vorübergehend nicht erreichbar …",
        "slow": "Es dauert länger als erwartet. Die Prüfung läuft weiter. Bitte die Stromversorgung nicht trennen.",
        "info": "Diese Seite offen lassen. CURNT verbindet sich automatisch wieder.",
        "failed": "Details auf der Systemseite oder im Update-Protokoll.",
        "back": "Zurück zu System",
    })
    # Request is generated server-side as hexadecimal. No external resources needed during reboot.
    data = json.dumps({"request": request, "labels": labels}, ensure_ascii=False).replace("<", "\\u003c")
    return """<!doctype html><html lang="%s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CURNT. · Update</title>
<style>body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;background:#f7f7f3;color:#0c0c0b;font:16px system-ui,sans-serif}
main{width:min(90%%,34rem);text-align:center;padding:24px;box-sizing:border-box}h1{font-size:clamp(3rem,12vw,4.5rem);letter-spacing:-.06em;margin:0 0 34px}h2{font-size:clamp(1.2rem,4vw,1.65rem);margin:18px 0 8px}p{line-height:1.55;color:#555650;margin:10px 0}#version{font-variant-numeric:tabular-nums}#spinner{margin:auto;width:36px;height:36px;border:3px solid #d5d6d0;border-top-color:#252621;border-radius:50%%;animation:rotate .9s linear infinite}#spinner[hidden],a[hidden]{display:none}@keyframes rotate{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){#spinner{animation:none}}a{display:inline-block;margin-top:18px;padding:12px 20px;background:#161714;color:white;text-decoration:none;border-radius:6px}</style>
</head><body><main><h1>CURNT.</h1><div id="spinner" aria-hidden="true"></div><h2 id="phase" role="status" aria-live="polite">%s</h2><p id="version"></p><p id="detail">%s</p><a id="back" href="/?page=system#update" hidden>%s</a></main>
<script>const d=%s, L=d.labels, started=Date.now(), q='?request='+encodeURIComponent(d.request);
const phase=document.getElementById('phase'), detail=document.getElementById('detail'), version=document.getElementById('version'), spinner=document.getElementById('spinner'), back=document.getElementById('back');
function show(key){const label=L[key];if(label&&phase.textContent!==label)phase.textContent=label;}
let last='queued';
async function poll(){const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),4500);
try{const r=await fetch('/api/master-update-status'+q,{cache:'no-store',signal:controller.signal});
if(!r.ok)throw Error('status');const s=await r.json();last=s.phase;show(last);version.textContent=s.version?'CURNT '+s.version:'';
if(last==='error'){spinner.hidden=true;detail.textContent=L.failed;back.hidden=false;return;}
if(last==='complete'||last==='current'){spinner.hidden=true;detail.textContent='';setTimeout(()=>location.replace('/system/update-return'+q),900);return;}
}catch(e){show(last==='rebooting'||last==='starting'?'rebooting':last==='installing'?'installing':'offline');}
finally{clearTimeout(timeout);}
if(Date.now()-started>600000){detail.textContent=L.slow;back.hidden=false;}setTimeout(poll,2000);}
setTimeout(poll,300);</script></body></html>""" % (("en" if en else "de"), html.escape(labels["queued"]), html.escape(labels["info"]), html.escape(labels["back"]), data)
