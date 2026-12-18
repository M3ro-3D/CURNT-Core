#!/usr/bin/env python3
import argparse, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from curnt.integration_catalog import markdown
p=argparse.ArgumentParser(); p.add_argument('--check',action='store_true'); a=p.parse_args()
for filename, lang in (('INTEGRATIONS.md','de'),('INTEGRATIONS.en.md','en')):
    path=ROOT/filename; expected=markdown(lang)
    if a.check:
        if not path.exists() or path.read_text(encoding='utf-8')!=expected: raise SystemExit('Stale: '+filename)
    else: path.write_text(expected,encoding='utf-8')
print('Integration reference: OK (DE/EN)')
