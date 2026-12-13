#!/usr/bin/env python3
"""Prepare baseline JPEG animation frames from the shipped logo and UI code.
Desktop adapter approximates font and rasterizer; each enable-mask has its own
reveal so a disabled app is never shown as enabled. No device I/O.
"""
from pathlib import Path
import io,struct,math
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
# Load the same UI renderer adapter as the layout regression (no fixtures).
source=(ROOT/'scripts/render_presto_rc28.py').read_text().split('def dev(id,name,**kw):')[0]
namespace={'__file__':str(ROOT/'scripts/render_presto_rc28.py'),'__name__':'animation_builder'}
exec(compile(source,'desktop_adapter','exec'),namespace)
ns=namespace['ns'];assets=ROOT/'presto_badgeware/curnt_presto_assets'

def encode(im):
    out=io.BytesIO();im.convert('RGB').save(out,'JPEG',quality=83,subsampling=2,progressive=False);return out.getvalue()

def write_pack(name,frames):
    frames=list(frames)
    with (assets/name).open('wb') as f:
        f.write(b'CV28'+struct.pack('<HH',len(frames),max(map(len,frames))))
        for jpeg in frames:f.write(struct.pack('<I',len(jpeg)));f.write(jpeg)
    return len(frames),max(map(len,frames)),(assets/name).stat().st_size

def morph():
    for i in range(13):
        original=Image.open(assets/('morph%02d.png'%i)).convert('RGB')
        # Match the real splash background exactly; keep the existing logo art.
        canvas=Image.new('RGB',(480,480),(18,18,18));canvas.paste(original,(168,168))
        yield encode(canvas)
    # Smooth reduction of the last morph glyph into the central hub size.
    last=Image.open(assets/'morph12.png').convert('RGB')
    for size in (128,112,96,80):
        canvas=Image.new('RGB',(480,480),(18,18,18));frame=last.resize((size,size),Image.Resampling.LANCZOS);canvas.paste(frame,((480-size)//2,(480-size)//2));yield encode(canvas)

def reveal(mask):
    ns['config']['apps']=[bool(mask&(1<<i)) for i in range(4)];ns['highlighted']=-1
    for i in range(11):
        f=.10+.90*(1-(1-i/10)**2)
        ns['menu'](f);yield encode(ns['d'].im)

# Store direct-file copies for the known native open_file path. For a device
# with all apps enabled, even a missing open_RAM method needs no live reveal.
frames=list(morph())
print('morph',write_pack('start-morph.dat',frames))
for i,jpeg in enumerate(frames):(assets/('start-morph%02d.jpg'%i)).write_bytes(jpeg)
for m in range(16):
    frames=list(reveal(m));print('mask',m,write_pack('start-menu-%02x.dat'%m,frames))
    if m==15:
        for i,jpeg in enumerate(frames):(assets/('start-menu%02d.jpg'%i)).write_bytes(jpeg)
