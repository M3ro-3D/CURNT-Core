"""Private, data-only visual extension. No executable code or arbitrary CSS."""
import json
import re
from pathlib import Path
from curnt.atomic_io import atomic_write_json

PALETTE = ("background", "foreground", "muted", "panel", "track")
ACCENTS = ("music", "room", "print", "timer", "agenda", "av")
_RESERVED = {"standard", "light", "dark", "system", "lumen", "slate", "rack", "velvet"}
RACK = {'format': 1, 'id': 'rack', 'label': 'RACK', 'layout': 'console', 'palette': {'background': '#C9CDCB', 'foreground': '#303630', 'muted': '#505856', 'panel': '#E3E6E3', 'track': '#747E7F'}, 'accents': {'music': '#A8400F', 'room': '#A8400F', 'print': '#A8400F', 'timer': '#A8400F', 'agenda': '#A8400F', 'av': '#A8400F'}}

SLATE = {'format': 1, 'id': 'slate', 'label': 'SLATE', 'layout': 'console', 'palette': {'background': '#101E2B', 'foreground': '#EDF5FA', 'muted': '#A9BAC6', 'panel': '#1C2D3B', 'track': '#40515E'}, 'accents': {'music': '#B4ADF1', 'room': '#94D0DC', 'print': '#A5D7B6', 'timer': '#F3CB88', 'agenda': '#A4BDD2', 'av': '#E0AD9D'}}

# Built-in hardware-style theme. The LED colour is independent of text and
# surfaces, and is shared by all authenticated clients of this Master.
VELVET_LED_COLORS = {"violet": "#D3D8FF", "red": "#FF525B", "blue": "#55A9FF"}
VELVET = {"format": 1, "id": "velvet", "label": "VELVET", "layout": "console",
          "palette": {"background": "#18191D", "foreground": "#E5E7EC",
                      "muted": "#A9AEB9", "panel": "#1E1F23", "track": "#34363B"},
          "accents": {key: "#E5E7EC" for key in ACCENTS}}
def velvet_led(private):
    try:
        value = json.loads((Path(private) / "extensions" / "velvet.json").read_text(encoding="utf-8"))
        selected = value.get("led")
        return selected if selected in VELVET_LED_COLORS else "violet"
    except (OSError, ValueError, TypeError, AttributeError):
        return "violet"

def set_velvet_led(private, selected):
    if selected not in VELVET_LED_COLORS:
        raise ValueError("Ungültige LED-Farbe / Invalid LED color")
    p = Path(private) / "extensions" / "velvet.json"
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    atomic_write_json(p, {"led": selected})

def velvet_spec(selected="violet"):
    return dict(VELVET, led_color=VELVET_LED_COLORS.get(selected, VELVET_LED_COLORS["violet"]))

def canonical_theme(ident):
    # Retired identifiers remain reserved, but never offered as choices.
    # SLATE was the dark console predecessor of VELVET.
    if ident == "lumen": return "rack"
    if ident == "slate": return "velvet"
    return ident

def presto_choices(extension=None):
    return [RACK, velvet_spec()] + ([extension] if extension else [])

def presto_spec(ident, extension=None, led="violet"):
    ident = canonical_theme(ident)
    # A dedicated renderer identifier is intentionally Presto-only. Older
    # clients ignore unknown layouts instead of painting a hybrid Orbit shell.
    if ident == "velvet": return dict(velvet_spec(led), layout="velvet")
    return next((t for t in presto_choices(extension) if t["id"] == ident), None)

def tufty_choices(extension=None):
    return [RACK, velvet_spec()] + ([extension] if extension and extension['layout']=='console' else [])

def tufty_spec(ident, extension=None, led="violet"):
    ident = canonical_theme(ident)
    if ident == 'velvet': return velvet_spec(led)
    return next((t for t in tufty_choices(extension) if t['id']==ident), None)

def location(private):
    return Path(private) / "extensions" / "theme.json"

def _luminance(value):
    rgb = [int(value[i:i+2],16)/255 for i in (1,3,5)]
    return sum(k*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for k,v in zip((.2126,.7152,.0722),rgb))

def _contrast(a,b):
    v,w=sorted((_luminance(a),_luminance(b)))
    return (w+.05)/(v+.05)

def validate(value):
    if not isinstance(value,dict) or set(value)!={"format","id","label","layout","palette","accents"} or type(value["format"]) is not int or value["format"]!=1:
        raise ValueError("Nicht unterstütztes Designformat / Unsupported theme format")
    ident,label=value["id"],value["label"]
    if not isinstance(ident,str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}",ident) or ident in _RESERVED:
        raise ValueError("Ungültige Design-ID / Invalid theme ID")
    if not isinstance(label,str) or not 1<=len(label)<=60 or not label.strip() or any(not c.isprintable() for c in label):
        raise ValueError("Ungültiger Designname / Invalid theme name")
    if value["layout"] not in ("segmented", "console"):
        raise ValueError("Nicht unterstütztes Layout / Unsupported layout")
    for group,keys in (("palette",PALETTE),("accents",ACCENTS)):
        d=value[group]
        if not isinstance(d,dict) or set(d)!=set(keys) or any(not isinstance(c,str) or not re.fullmatch(r"#[a-fA-F0-9]{6}",c) for c in d.values()):
            raise ValueError("Ungültige Farben / Invalid colors")
    p=value["palette"]
    if any(_contrast(p[t],p[b])<4.5 for t in ("foreground","muted") for b in ("background","panel","track")) or any(_contrast(c,p["background"])<4.5 or _contrast(c,p["panel"])<3 for c in value["accents"].values()):
        raise ValueError("Unzureichender Farbkontrast / Insufficient contrast")
    return value

def load(private):
    try:
        p=location(private)
        if p.stat().st_size>8192:return None
        return validate(json.loads(p.read_text(encoding="utf-8")))
    except (OSError,ValueError,TypeError):
        return None

def install(private, filename, content):
    if not str(filename).lower().endswith(".curnt") or not 0<len(content)<=8192:
        raise ValueError("Design-Datei (.curnt, max. 8 KiB) erforderlich / Theme file required")
    try:
        value=validate(json.loads(content.decode("utf-8")))
    except (UnicodeError,json.JSONDecodeError):
        raise ValueError("Ungültige Design-Datei / Invalid theme file") from None
    p=location(private)
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    atomic_write_json(p,value)
    return value

def remove(private):
    location(private).unlink(missing_ok=True)
