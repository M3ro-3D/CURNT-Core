import json, tempfile, unittest, types
from pathlib import Path
from unittest.mock import patch, Mock
from curnt.services import mixed_music as m, music_assistant as ma, tufty_music_api as api, android_search as search, room_targets as rt, badgeware

class Mixed(unittest.TestCase):
 def setUp(self):
  self.cfg={'hardware':'android','provider':'spotify_direct','token':'x'*32,'presto_music_target':'Native','_room_id':'r','_room_targets':{'spotify_direct':'Native','music_assistant':'MA'},'_music_priority':'spotify_direct','media_categories':['playlists','albums','artists','tracks']}
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.patches=[patch.object(api,'SETTINGS',self.root/'tufty_music.json'),patch.object(ma,'enabled',return_value=True),patch.object(api.profiles,'scope',return_value='account-a'),patch.object(api.profiles,'verify'),patch.object(api,'library_scope',side_effect=lambda c:str(c.get('_room_targets'))),patch('curnt.services.radio_handoff.busy',return_value=False),patch('curnt.services.raumfeld_live.busy',return_value=False)];[p.start() for p in self.patches];search.RESULTS.clear();search.LAST.clear()
  self.native={'id':'spotify:album:abc','name':'Same','media_type':'album'};self.other=m.row({'uri':'library://album/1','name':'Same','provider_mappings':[{'provider_domain':'spotify','item_id':'abc'}]},'album');self.duplicate_name=m.row({'uri':'library://album/2','name':'Same'},'album');self.service=Mock();self.service.call.return_value=None
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  self.temp.cleanup()
 def payload(self,**kw):return {'_android_client':True,'action':'play_media','category':'albums','value':'library://album/2','source':'Native','expected_source':'Native','expected_account_scope':'account-a',**kw}
 def test_enabled_and_legacy(self):
  self.assertTrue(m.enabled(self.cfg,api));self.assertFalse(m.enabled({**self.cfg,'hardware':'presto'},api));self.assertFalse(m.enabled({**self.cfg,'_room_targets':{}},api));self.assertFalse(m.enabled({**self.cfg,'presto_music_target':'Other'},api))
 def test_dedup(self):
  self.assertEqual(m.merge([self.native],[self.other,self.duplicate_name]),[self.native,self.duplicate_name]);self.assertEqual(m.merge([self.native],[self.other,self.duplicate_name],'music_assistant'),[self.other,self.duplicate_name])
 def test_bookmark_beats_priority(self):
  self.assertEqual(m.merge([self.native],[self.other,self.duplicate_name],'music_assistant',[self.native['id']]),[self.duplicate_name,self.native])
 def test_uri_reject(self):
  for x in ('https://album/1','library://track/1','library://album/1\n','library://album/1?x=y'):self.assertIsNone(m.uri_parts(x,'album'))
 def test_search_combines_and_scopes(self):
  native=Mock();native.token_path=self.root/'token.json';native._api.return_value={'albums':{'items':[{'uri':'spotify:album:abc','name':'Same'}]}};self.service.call.return_value={'albums':[{'uri':'library://album/2','name':'Same'}]}
  with patch.object(api,'bridge',return_value=native),patch.object(m,'client',return_value=self.service):
   out=search.search(self.cfg,{},'Same','albums',api);self.assertEqual([x['id'] for x in out['items']],['spotify:album:abc','library://album/2']);r=out['items'][1];p=self.payload(search_ref=r['search_ref']);self.assertEqual(search.resolve(self.cfg,p,api)['_provider'],'music_assistant')
   with self.assertRaises(ValueError):search.resolve({**self.cfg,'_room_targets':{'spotify_direct':'Native','music_assistant':'Different'}},p,api)
 def test_partial_search(self):
  native=Mock();native.token_path=self.root/'token.json';native._api.side_effect=OSError('offline');self.service.call.return_value={'albums':[{'uri':'library://album/2','name':'Same'}]}
  with patch.object(api,'bridge',return_value=native),patch.object(m,'client',return_value=self.service):
   out=search.search(self.cfg,{},'Same','albums',api);self.assertTrue(out['partial']);self.assertEqual(len(out['items']),1)
 def test_catalogue_browse(self):
  self.service.read.return_value=[{'uri':'library://track/3','name':'Chapter'}]
  with patch.object(ma,'items',return_value=[self.duplicate_name]),patch.object(m,'client',return_value=self.service):
   out=search.browse(self.cfg,{},'albums','library://album/2','',0,api);self.assertEqual(out['items'][0]['id'],'library://track/3');self.assertEqual(out['category'],'tracks')
   self.service.read.assert_called_once_with('music/albums/album_tracks',ttl=60,item_id='2',provider_instance_id_or_domain='library')
 def test_ma_play_target(self):
  with patch.object(m,'client',return_value=self.service),patch.object(ma,'items',return_value=[self.duplicate_name]),patch.object(ma,'player_queue',return_value=({'player_id':'MA-ID'},{})),patch.object(api,'_single_state',return_value={'source':'Other','playing':True}):
   self.assertTrue(api.command(self.cfg,{},self.payload())['accepted']);self.service.call.assert_called_once_with('player_queues/play_media',queue_id='MA-ID',media='library://album/2',option='replace')
 def test_no_unadvertised_or_wrong_room(self):
  with patch.object(m,'client',return_value=self.service),patch.object(ma,'items',return_value=[]):
   for p in [self.payload(),self.payload(source='Other'),self.payload(expected_account_scope='other')]:
    with self.assertRaises(ValueError):api.command(self.cfg,{},p)
   self.service.call.assert_not_called()
 def test_group_reject(self):
  with patch.object(m,'client',return_value=self.service),patch.object(ma,'items',return_value=[self.duplicate_name]),patch.object(ma,'player_queue',return_value=({'player_id':'MA-ID'},{})),patch.object(api,'_single_state',return_value={'source':'Native','actual_source':'Native, Other','playing':True}):
   with self.assertRaises(ValueError):api.command(self.cfg,{},self.payload())
   self.service.call.assert_not_called()
 def test_switch_pause_exact_device(self):
  live={'source':'Native','playing':True,'device_id':'native-id'};provider=Mock();provider.state.return_value=live
  with patch.object(m,'client',return_value=self.service),patch.object(ma,'items',return_value=[self.duplicate_name]),patch.object(ma,'player_queue',return_value=({'player_id':'MA-ID'},{})),patch.object(api,'_single_state',return_value=live),patch.object(api,'bridge',return_value=provider):
   api.command(self.cfg,{},self.payload());provider.command.assert_called_once_with('pause',device_id='native-id');self.service.call.assert_called_once()
 def test_state_projection_and_conflict(self):
  other={'source':'MA','playing':True,'ha_state':'playing','audio_source':'music_assistant'}
  with patch.object(m,'client',return_value=self.service),patch.object(ma,'state',return_value=other),patch.object(api,'_single_state',return_value={'source':'Other','playing':True}) as native:
   x=api.get_state(self.cfg,{});self.assertEqual((x['source'],x['actual_source']),('Native','MA'));native.return_value={'source':'Native','playing':True};self.assertTrue(api.get_state(self.cfg,{})['mixed_conflict'])
 def test_native_play_route(self):
  with patch.object(api,'bridge'),patch.object(api,'library_items',return_value=[self.native]),patch.object(m,'stop_ma_if_playing') as stop,patch.object(api,'_single_command',return_value={'accepted':True}) as native:
   p=self.payload(value=self.native['id']);self.assertTrue(api.command(self.cfg,{},p)['accepted']);stop.assert_called_once();native.assert_called_once_with(self.cfg,{},p)
 def test_native_control_and_ma_control(self):
  with patch.object(m,'client',return_value=self.service),patch.object(ma,'state',return_value={'ha_state':'idle'}),patch.object(api,'_single_state',return_value={'source':'Other','playing':True}),patch.object(api,'_single_command',return_value={'accepted':True}) as native,patch.object(ma,'control',return_value={'accepted':True}) as other:
   p=self.payload(action='pause',audio_source='music_assistant');api.command(self.cfg,{},p);other.assert_called_once_with(self.service,'MA','pause',p.get('value'));native.assert_not_called();api.command(self.cfg,{},self.payload(action='pause',audio_source=''));native.assert_called_once()
 def test_room_no_nfc_and_legacy_keep(self):
  p=self.root/'tufty_music.json';rid=rt.save(p,'Office','',{x:rt.KEEP for x in rt.PROVIDERS},'spotify_direct');d=json.loads(p.read_text());self.assertEqual(d['room_control_rooms'][rid]['docks'],[]);self.assertNotIn('nfc_room_assignments',d)
  d['badgeware']={'phone':{'name':'Phone','token':'x'*32,'hardware':'android','provider':'spotify_direct','presto_room_id':rid,'presto_music_target':'old','presto_room_targets':{rid:'old'}}};p.write_text(json.dumps(d));rt.save(p,'Office',rid,{**{x:rt.KEEP for x in rt.PROVIDERS},'spotify_direct':'new','music_assistant':'ma'},'music_assistant');d=json.loads(p.read_text());self.assertEqual(rt.target(d,rid,'spotify_direct','old'),'new');self.assertEqual(rt.target(d,rid,'home_assistant','legacy'),'legacy');self.assertEqual(rt.priority(d,rid),'music_assistant');self.assertEqual(d['badgeware']['phone']['presto_music_target'],'old');self.assertEqual(badgeware.presto_room_choices(d,'phone')[rid]['music_target'],'new')
if __name__=='__main__':unittest.main(verbosity=2)
