import json, tempfile, time, unittest
from datetime import datetime, timezone
from pathlib import Path
from curnt.services import spotify_bookmarks as b
from unittest.mock import patch

A='spotify:album:Book1'; B='spotify:album:Other'
def track(n,disc=1,album=A):
 return {'uri':f'spotify:track:C{disc}N{n}', 'name':f'Kapitel {n}', 'album':{'uri':album,'name':'Buch'},'track_number':n,'disc_number':disc,'duration_ms':100000}
def liked(n,stamp=2000,disc=1,album=A):
 return {'added_at':datetime.fromtimestamp(stamp,timezone.utc).isoformat(),'track':track(n,disc,album)}
class Provider:
 def __init__(self,path,auth='a'):
  self.token_path=path;self.authorization_id=auth;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps({'authorization_id':auth}));self.calls=[];self.pages={};self.on_read=None
 def _api(self,path):
  self.calls.append(path)
  if self.on_read:self.on_read(path)
  if path=='/me/player':return {'device':{'name':'Wohnzimmer','id':'device'},'item':track(5),'progress_ms':3000}
  if path=='/tracks/C1N5':return track(5)
  return self.pages.get(path,{'items':[],'next':None})
class Sync(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.p=Provider(Path(self.temp.name)/'token.json');self.row={'album_uri':A,'track_uri':track(5)['uri'],'album':'Buch','chapter':'5','position_ms':3000,'saved_at':1000,'disc_number':1,'track_number':5}; b._change(self.p,A,self.row);b._SYNC_LAST.clear()
 def tearDown(self):self.temp.cleanup()
 def page(self,items,offset=0,next=False):self.p.pages['/me/tracks?limit=50&offset='+str(offset)]={'items':items,'next':'yes' if next else None}
 def test_forward_and_highest(self):
  self.page([liked(8),liked(12),liked(9)]);self.assertEqual(b.sync_liked(self.p),1);r=b.find(self.p,A);self.assertEqual((r['track_number'],r['position_ms'],r['liked_after']),(12,0,1000));self.assertEqual(b.sync_liked(self.p),0);self.assertEqual(len(self.p.calls),1)
 def test_old_earlier_same_unrelated(self):
  self.page([liked(30,999),liked(2),liked(5),liked(99,album=B)]);self.assertEqual(b.sync_liked(self.p),0);self.assertEqual(b.find(self.p,A),self.row)
 def test_disc_order(self):
  self.page([liked(1,disc=2),liked(90)]);b.sync_liked(self.p);self.assertEqual((b.find(self.p,A)['disc_number'],b.find(self.p,A)['track_number']),(2,1))
 def test_pagination(self):
  self.page([liked(8)],next=True);self.page([liked(20,1500)],50);b.sync_liked(self.p);self.assertEqual(b.find(self.p,A)['track_number'],20)
 def test_legacy(self):
  b._change(self.p,A,{k:v for k,v in self.row.items() if k not in ('disc_number','track_number')});self.page([liked(9)]);b.sync_liked(self.p);self.assertEqual(b.find(self.p,A)['track_number'],9)
 def test_account(self):
  other=Provider(Path(self.temp.name)/'other'/'token.json','b');self.assertEqual(b.sync_liked(other),0);self.assertFalse(other.calls);self.assertEqual(b.find(self.p,A),self.row)
 def test_removed_concurrently(self):
  self.page([liked(20)]);self.p.on_read=lambda p:b.remove(self.p,A);self.assertEqual(b.sync_liked(self.p),0);self.assertIsNone(b.find(self.p,A))
 def test_manual_edit_wins(self):
  self.page([liked(20)]);new={**self.row,'position_ms':5000};self.p.on_read=lambda p:b._change(self.p,A,new);self.assertEqual(b.sync_liked(self.p),0);self.assertEqual(b.find(self.p,A),new)
 def test_unauthorized_change(self):
  self.page([liked(20)]);self.p.on_read=lambda p:self.p.token_path.write_text(json.dumps({'authorization_id':'new'}));self.assertEqual(b.sync_best_effort(self.p),0)
 def test_error_retains(self):
  def error(p):raise OSError('offline')
  self.p.on_read=error;self.assertEqual(b.sync_best_effort(self.p),0);self.assertEqual(b.find(self.p,A),self.row)
 def test_no_bookmarks_no_api(self):
  b.remove(self.p,A);self.assertEqual(b.sync_liked(self.p),0);self.assertEqual(self.p.calls,[])
 def test_only_read(self):
  self.page([liked(10)]);b.sync_liked(self.p);self.assertEqual(self.p.calls,['/me/tracks?limit=50&offset=0'])
if __name__=='__main__':unittest.main(verbosity=2)
