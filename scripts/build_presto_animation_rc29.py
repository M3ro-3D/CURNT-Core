#!/usr/bin/env python3
"""Precompute cropped JPEG fallback and zlib-compressed RGB565 patches from actual UI.
Each pack has only the union of changed pixels, aligned to 8-pixel bounds.
Big-endian RGB565 is verified at runtime, no blind writes to a framebuffer.
"""
from pathlib import Path
import io,struct,zlib
import numpy as np
from PIL import Image,ImageChops
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/'scripts/render_presto_rc28.py').read_text().split('def dev(id,name,**kw):')[0]
g={'__file__':str(ROOT/'scripts/render_presto_rc28.py'),'__name__':'animation_builder'};exec(compile(source,'desktop_adapter','exec'),g)
ns=g['ns'];assets=ROOT/'presto_badgeware/curnt_presto_assets'
BG=(18,18,18)
def blank():return Image.new('RGB',(480,480),BG)
def morph():
    for i in range(13):
        canvas=blank();canvas.paste(Image.open(assets/('morph%02d.png'%i)).convert('RGB'),(168,168));yield canvas
    last=Image.open(assets/'morph12.png').convert('RGB')
    for size in (128,112,96,80):
        canvas=blank();canvas.paste(last.resize((size,size),Image.Resampling.LANCZOS),((480-size)//2,(480-size)//2));yield canvas

def reveal(mask):
    ns['config']['apps']=[bool(mask&(1<<i)) for i in range(4)];ns['highlighted']=-1
    for i in range(11):
        # Smooth ease-out with an intact central hub. No crosshair or radial gaps.
        f=.04+.96*(1-(1-i/10)**2)
        ns['menu'](f);yield ns['d'].im.copy()

def pack(name,frames,base,files=None):
    records=[];mx=0;totalpix=0
    for i,im in enumerate(frames):
        bb=ImageChops.difference(im,base).getbbox();base=im
        if bb is None:bb=(232,232,248,248)
        # Include margin for JPEG block boundaries and rounding errors.
        l,t,r,b=bb;l=max(0,(l-8)//8*8);t=max(0,(t-8)//8*8);r=min(480,(r+15)//8*8);b=min(480,(b+15)//8*8)
        patch=im.crop((l,t,r,b));w,h=patch.size
        rgb=np.asarray(patch,dtype=np.uint16);words=((rgb[:,:,0]>>3)<<11)|((rgb[:,:,1]>>2)<<5)|(rgb[:,:,2]>>3)
        raw=words.astype('>u2').tobytes();z=zlib.compress(raw,level=6,wbits=12)
        out=io.BytesIO();patch.save(out,'JPEG',quality=84,subsampling=0,progressive=False);jpeg=out.getvalue()
        records.append(struct.pack('<HHHHII',l,t,w,h,len(z),len(jpeg))+z+jpeg);mx=max(mx,len(raw));totalpix+=w*h
        if files:(assets/(files%i)).write_bytes(jpeg)
    with (assets/name).open('wb') as f:
        f.write(b'CV29'+struct.pack('<HI',len(records),mx));f.writelines(records)
    print(name,len(records),(assets/name).stat().st_size,'bytes','patch pixels',totalpix,'vs',len(records)*480*480,'max raw',mx)
frames=list(morph());pack('start-morph.dat',frames,blank(),'start-morph%02d.jpg')
for m in range(16):pack('start-menu-%02x.dat'%m,reveal(m),blank(),'start-menu%02d.jpg' if m==15 else None)
