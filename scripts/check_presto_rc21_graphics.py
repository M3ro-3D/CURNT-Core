#!/usr/bin/env python3
"""Host-side contracts only; does not emulate rendering or timing."""
from pathlib import Path
import sys, types, math, ast, unittest, tempfile
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'presto_badgeware')]
class Polygon:
    def arc(self,*args): self.shape=('arc',args)
    def circle(self,*args): self.shape=('circle',args)
class Display:
    def set_pen(self,p): self.pen=p
class Vector:
    def __init__(self):self.calls=[]
    def draw(self,p):self.calls.append(p.shape)
with patch.dict(sys.modules,{'picovector':types.SimpleNamespace(Polygon=Polygon)}):
    import curnt_presto_gfx as gfx
import curnt_presto_api as api
from curnt.services import presto_download,badgeware_package
class Graphics(unittest.TestCase):
    def render(self,n,full=False):
        v=Vector();gfx.arc(Display(),v,n,0,full);return v.calls
    def test_zero(self):self.assertEqual(self.render(0),[])
    def test_open(self):
        for n in (1,25,50,76,100):
            c=self.render(n);self.assertEqual(c[0],('arc',(240,240,126,315-270*n/100,315,10)))
            self.assertEqual(c[1],('circle',(*gfx.point(0),5)))
            self.assertEqual(c[2],('circle',(*gfx.point(n),5)))
    def test_full(self):
        self.assertEqual(self.render(100,True),[('circle',(240,240,126,10))])
        self.assertEqual(self.render(79,True)[0],('arc',(240,240,126,180-360*79/100,180,10)))
        self.assertEqual(gfx.point(0,True),(240,114))
    def test_direction(self):
        self.assertEqual(gfx.point(0),(151,329));self.assertEqual(gfx.point(50),(240,114));self.assertEqual(gfx.point(100),(329,329))
    def test_text_origin(self):
        self.assertEqual(gfx.text_origin((-2,-15,60,30),240,240,'center'),(212,240))
        self.assertEqual(gfx.value_size('78%'),44);self.assertEqual(gfx.value_size('00:05:00'),36)
    def test_brightness(self):
        a=[];p=types.SimpleNamespace(set_backlight=a.append)
        self.assertTrue(gfx.apply_brightness(p,.35));self.assertEqual(a,[.35])
        for bad in (None,True,-1,35,'50'):self.assertFalse(gfx.apply_brightness(p,bad))
        self.assertEqual(api.brightness(35),.35);self.assertIsNone(api.brightness(None))
    def test_api_room(self):
        responses=[{'fixed_room':'room','rooms':[{'id':'room','name':'Esszimmer'}],'brightness':35},{'name':'Esszimmer','categories':[]}]
        with patch.object(api,'get',side_effect=responses) as get:
            r=api.read(1);self.assertEqual(r['_presto_brightness'],.35);self.assertEqual(r['name'],'Esszimmer');self.assertEqual(get.call_args.args[0],'room/state?room=room')
    def test_api_brightness(self):
        with patch.object(api,'get',return_value={'display_brightness':.7}):self.assertEqual(api.read(0)['_presto_brightness'],.7)
        with patch.object(api,'get',return_value={'brightness':70}):self.assertEqual(api.read(3)['_presto_brightness'],.7)
        with patch.object(api,'get',side_effect=[{'brightness':70,'printers':[{'id':'one'}]},{}]):self.assertEqual(api.read(2)['_presto_brightness'],.7)
    def test_package(self):
        raw=presto_download.archive();ver,payload=badgeware_package.parse(raw)
        self.assertEqual(ver,'0.7.7rc21');self.assertIn('curnt_presto_gfx.py',payload)
        self.assertEqual((ver,payload),badgeware_package.bundled())
    def test_syntax(self):
        for p in (ROOT/'presto_badgeware').glob('*.py'):ast.parse(p.read_text())
if __name__=='__main__':unittest.main(verbosity=2)
