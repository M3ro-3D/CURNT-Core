#!/usr/bin/env python3
"""Offline regression tests for edition-specific stable releases."""
from __future__ import annotations
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from curnt import update_release as update

CORE = 'https://api.github.com/repos/M3ro-3D/CURNT-Core'
FULL = 'https://api.github.com/repos/M3ro-3D/CURNT'
CURRENT = (Path(__file__).resolve().parents[1]/'VERSION').read_text().strip()
major, minor, patch_version = map(int, CURRENT.split('rc')[0].split('hf')[0].split('ht')[0].split('.'))
NEXT = f'{major}.{minor}.{patch_version+1}'


def payload(core=True, tag='v'+NEXT):
    return {'tag_name': tag, 'draft': False, 'prerelease': False,
            'tarball_url': FULL + '/tarball/' + tag,
            'assets': [{'name': 'curnt-core-' + tag.removeprefix('v') + '.tar.gz', 'state': 'uploaded', 'url': CORE + '/releases/assets/123'}]}


def archive(edition='core', version=NEXT):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w:gz') as tar:
        for name, content in {'VERSION':version+'\n', 'EDITION':edition+'\n', 'scripts/install.sh':'#!/bin/sh\n'}.items():
            b = content.encode(); info = tarfile.TarInfo('repo/'+name); info.size = len(b); info.mode = 0o755; tar.addfile(info, io.BytesIO(b))
    return io.BytesIO(data.getvalue())


class Contract(unittest.TestCase):
    def check_release(self, core, p, token='', error=False):
        with patch('curnt.edition.is_core', return_value=core), patch.object(update, '_open', return_value=io.BytesIO(json.dumps(p).encode())) as opened:
            if error:
                with self.assertRaises(ValueError): update.latest_release(token=token)
            else:
                result = update.latest_release(token=token)
                req = opened.call_args.args[0]
                self.assertEqual(req.full_url, (CORE if core else FULL)+'/releases/latest')
                self.assertEqual(req.get_header('Authorization'), None if core or not token else 'Bearer '+token)
                return result
    def test_version(self):
        self.assertEqual(update.VERSION, CURRENT)
        self.assertLess(update._version('0.7.0'),update._version(update.VERSION))
        self.assertLess(update._version('0.7.2'),update._version(update.VERSION))
        self.assertLess(update._version('0.7.3rc4'),update._version(update.VERSION))
        self.assertEqual(update._version(update.VERSION),update._version('v'+CURRENT))
        self.assertLess(update._version('0.7.5rc3'),update._version(update.VERSION))
    def test_core_public(self):
        result=self.check_release(True,payload(), 'legacy-private-test-token')
        self.assertEqual(result['repository'], 'M3ro-3D/CURNT-Core')
        self.assertEqual(result['tarball_url'], CORE+'/releases/assets/123')
        self.assertTrue(result['newer'] and result['asset'])
    def test_full_private(self):
        result=self.check_release(False,payload(False), 'private-test-token')
        self.assertEqual(result['repository'], 'M3ro-3D/CURNT')
        self.assertEqual(result['tarball_url'], FULL+'/tarball/v'+NEXT)
        self.assertTrue(result['newer'])
    def test_current(self):
        if 'rc' not in CURRENT:
            self.assertFalse(self.check_release(True,payload(tag='v'+CURRENT))['newer'])
        self.assertFalse(self.check_release(True,payload(tag='v0.7.2'))['newer'])
        self.assertFalse(self.check_release(True,payload(tag='v0.7.3'))['newer'])
    def test_wrong_core_repository(self):
        p=payload(); p['assets'][0]['url']=FULL+'/releases/assets/123'; self.check_release(True,p,error=True)
    def test_wrong_full_repository(self):
        p=payload(); p['tarball_url']=CORE+'/tarball/v'+NEXT; self.check_release(False,p,error=True)
    def test_missing_asset(self):
        p=payload(); p['assets']=[]; self.check_release(True,p,error=True)
    def test_duplicate_asset(self):
        p=payload(); p['assets']*=2; self.check_release(True,p,error=True)
    def test_prerelease_draft_and_rc(self):
        for core in (True,False):
            for field in ('draft','prerelease'):
                p=payload(); p[field]=True; self.check_release(core,p,error=True)
            self.check_release(core,payload(tag='v0.7.3rc1'),error=True)
    def test_core_download_no_token(self):
        with tempfile.TemporaryDirectory() as td:
            config=Path(td)/'config.toml'; update.token_path(config).write_text('legacy-private-test-token')
            with patch('curnt.edition.is_core',return_value=True), patch('curnt.edition.edition_at',return_value='core'), patch('curnt.config.load_config',return_value=SimpleNamespace(path=config)), patch.object(update,'_open',side_effect=[io.BytesIO(json.dumps(payload()).encode()),archive()]) as opened, patch.object(update.subprocess,'run') as install:
                self.assertIn(NEXT,update.install_latest())
                self.assertEqual(opened.call_count,2)
                for call in opened.call_args_list: self.assertIsNone(call.args[0].get_header('Authorization'))
                self.assertEqual(opened.call_args.args[0].full_url,CORE+'/releases/assets/123')
                self.assertEqual(opened.call_args.args[0].get_header('Accept'),'application/octet-stream')
                install.assert_called_once()
            self.assertEqual(update.load_token(config),'legacy-private-test-token')
    def test_extract(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'archive.tar.gz';p.write_bytes(archive().getvalue())
            self.assertEqual((update._safe_extract(p,Path(td)/'out')/'VERSION').read_text().strip(),NEXT)

if __name__ == '__main__': unittest.main()
