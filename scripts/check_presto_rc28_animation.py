#!/usr/bin/env python3
"""Validate frame packs and the exact device playback logic without hardware."""
from pathlib import Path
import sys,types,time,io,struct
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];ASSETS=ROOT/'presto_badgeware/curnt_presto_assets'
sys.path.insert(0,str(ROOT/'presto_badgeware'))
clock=[0];time.ticks_ms=lambda:clock[0];time.ticks_diff=lambda a,b:a-b
class JPEG:
    def __init__(self,d):self.d=d;self.raw=None
    def open_RAM(self,raw):self.raw=bytes(raw)
    def open_file(self,p):self.raw=Path(p).read_bytes()
    def decode(self,x,y,scale):
        with Image.open(io.BytesIO(self.raw)) as im:
            assert im.format=='JPEG' and im.size==(480,480) and not im.info.get('progressive')
            im.load();self.d.append(self.raw)
class FileJPEG:
    def __init__(self,d):self.d=d;self.raw=None
    open_file=JPEG.open_file;decode=JPEG.decode
sys.modules['jpegdec']=types.SimpleNamespace(JPEG=JPEG,JPEG_SCALE_FULL=0)
sys.modules['pngdec']=types.SimpleNamespace(PNG=lambda d:None)
import curnt_presto_splash as mod
mod.ASSETS=str(ASSETS)+'/'
class Screen:
    def __init__(self):self.updates=0
    def update(self):self.updates+=1

def expected(name):
    with (ASSETS/name).open('rb') as f:
        magic=f.read(4);assert magic==b'CV28';n,m=struct.unpack('<HH',f.read(4));a=[]
        for _ in range(n):
            length=struct.unpack('<I',f.read(4))[0];assert 0<length<=m;a.append(f.read(length));assert len(a[-1])==length
        assert not f.read(1);return a
morph=expected('start-morph.dat')
for mask in range(16):
    screen=Screen();frames=[];a=mod.Animation(screen,frames,mask)
    for i in range(32):
        clock[0]+=20
        if a.step():break
    assert a.complete_reveal and screen.updates==28 and frames==morph+expected('start-menu-%02x.dat'%mask),(mask,a.frames)
    a.close()
# Same native open_file API as existing album-cover code, if RAM unavailable.
sys.modules['jpegdec'].JPEG=FileJPEG
screen=Screen();frames=[];a=mod.Animation(screen,frames,15)
for i in range(32):
    clock[0]+=20
    if a.step():break
assert a.complete_reveal and screen.updates==28 and frames==morph+expected('start-menu-0f.dat');a.close()
# Missing RAM support with disabled app never displays misleading all-enabled frames.
screen=Screen();frames=[];a=mod.Animation(screen,frames,1)
for i in range(32):
    clock[0]+=20
    if a.step():break
assert not a.complete_reveal and frames==morph and screen.updates==17;a.close()
print('PASS: all 16 enable masks, complete 28-frame sequence, baseline JPEG, native file fallback, disabled-app safe fallback')
