#!/usr/bin/env python3
"""CPython playback / format regression. No physical timing claims."""
from pathlib import Path
import sys,types,time,io,struct,zlib
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];ASSETS=ROOT/'presto_badgeware/curnt_presto_assets'
sys.path.insert(0,str(ROOT/'presto_badgeware'))
clock=[0];time.ticks_ms=lambda:clock[0];time.ticks_diff=lambda a,b:a-b
class DeflateIO(io.BytesIO):
 def __init__(self,f,fmt,wbits):super().__init__(zlib.decompress(f.read(),wbits))
sys.modules['deflate']=types.SimpleNamespace(DeflateIO=DeflateIO,ZLIB=1)
sys.modules['pngdec']=types.SimpleNamespace(PNG=lambda d:None)
class Display(bytearray):
 def __init__(self):super().__init__(480*480*2);self.set_pen(self.create_pen(18,18,18));self.rectangle(0,0,480,480)
 def create_pen(self,r,g,b):return struct.pack('>H',((r>>3)<<11)|((g>>2)<<5)|(b>>3))
 def set_pen(self,p):self.pen=p
 def rectangle(self,x,y,w,h):
  for yy in range(y,y+h):self[(yy*480+x)*2:(yy*480+x+w)*2]=self.pen*w
class NonBuffer:
 def __init__(self):self.buf=Display()
 def __getattr__(self,k):return getattr(self.buf,k)
class Screen:
 def __init__(self,d):self.d=d;self.presto=Display();self.updates=[]
 def partial_update(self,x,y,w,h):
  src=self.d if isinstance(self.d,Display) else self.d.buf
  for yy in range(y,y+h):self.presto[(yy*480+x)*2:(yy*480+x+w)*2]=src[(yy*480+x)*2:(yy*480+x+w)*2]
  self.updates.append((x,y,w,h))
class JPEG:
 def __init__(self,d):self.d=d;self.raw=None
 def open_RAM(self,raw):self.raw=bytes(raw)
 def open_file(self,p):self.raw=Path(p).read_bytes()
 def decode(self,x,y,scale):
  im=Image.open(io.BytesIO(self.raw));assert im.format=='JPEG' and not im.info.get('progressive');rgb=np.asarray(im.convert('RGB'),dtype=np.uint16);words=((rgb[:,:,0]>>3)<<11)|((rgb[:,:,1]>>2)<<5)|(rgb[:,:,2]>>3)
  w,h=im.size;raw=words.astype('>u2').tobytes();d=self.d if isinstance(self.d,Display) else self.d.buf
  for i in range(h):d[((y+i)*480+x)*2:((y+i)*480+x+w)*2]=raw[i*w*2:(i+1)*w*2]
class FileJPEG:
 def __init__(self,d):self.d=d;self.raw=None
 open_file=JPEG.open_file;decode=JPEG.decode
sys.modules['jpegdec']=types.SimpleNamespace(JPEG=JPEG,JPEG_SCALE_FULL=0)
import curnt_presto_splash as mod
mod.ASSETS=str(ASSETS)+'/'
def expected(name,fb):
 with (ASSETS/name).open('rb') as f:
  assert f.read(4)==b'CV29';n,m=struct.unpack('<HI',f.read(6));pix=0
  for _ in range(n):
   x,y,w,h,nz,nj=struct.unpack('<HHHHII',f.read(16));assert x+w<=480 and y+h<=480 and w*h*2<=m
   raw=zlib.decompress(f.read(nz));assert len(raw)==w*h*2;im=Image.open(io.BytesIO(f.read(nj)));assert im.size==(w,h);im.load()
   for i in range(h):fb[((y+i)*480+x)*2:((y+i)*480+x+w)*2]=raw[i*w*2:(i+1)*w*2]
   pix+=w*h
  assert not f.read(1);return pix
for mask in range(16):
 d=Display();p=Screen(d);a=mod.Animation(p,d,mask);assert a.mode=='rgb565-draw'
 for i in range(32):
  clock[0]+=40
  if a.step():break
 assert a.complete_reveal and a.frames==28 and len(p.updates)==29,(mask,a.frames,len(p.updates))
 out=Display();pix=expected('start-morph.dat',out)+expected('start-menu-%02x.dat'%mask,out)
 assert p.presto==out,(mask,'pixel reconstruction');assert pix<28*480*480/2;a.close()
# Scanout path: validated pixels only, no copies from stale drawing buffer.
d=NonBuffer();p=Screen(d);a=mod.Animation(p,d,15);assert a.mode=='rgb565-front'
for i in range(32):
 clock[0]+=40
 if a.step():break
out=Display();expected('start-morph.dat',out);expected('start-menu-0f.dat',out)
assert a.complete_reveal and a.frames==28 and p.presto==out and len(p.updates)==2;a.close()
# Force missing native deflate, verify actual crop dimensions and partial updates.
sys.modules['deflate']=None
for decoder in (JPEG,FileJPEG):
 sys.modules['jpegdec'].JPEG=decoder;d=Display();p=Screen(d);a=mod.Animation(p,d,15)
 assert a.mode==('jpeg-ram' if decoder is JPEG else 'jpeg-file')
 for i in range(32):
  clock[0]+=40
  if a.step():break
 assert a.complete_reveal and a.frames==28 and len(p.updates)==29;a.close()
# File-only decoder with disabled apps may not use all-enabled JPEGs.
d=Display();p=Screen(d);a=mod.Animation(p,d,1)
for i in range(32):
 clock[0]+=40
 if a.step():break
assert a.frames==17 and not a.complete_reveal;a.close()
print('PASS: 16 masks, RGB565 drawing buffer, scanout path, cropped JPEG RAM/file fallback, exact RGB565 reconstruction, disabled-app safe fallback')
