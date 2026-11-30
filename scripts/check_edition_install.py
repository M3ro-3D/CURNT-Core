#!/usr/bin/env python3
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from curnt.edition import edition_at

def check(source,target):
    edition=edition_at(source)
    # An existing private configuration without an edition marker is legacy Full.
    if any((target/p).exists() for p in ('EDITION','VERSION','private','venv','curnt')) and edition_at(target)!=edition:
        raise ValueError('Editionswechsel auf bestehender Installation nicht freigegeben. Separate Installation erforderlich.')
    return edition
if __name__=='__main__':
    try: print(check(Path(sys.argv[1]),Path(sys.argv[2])))
    except (OSError,ValueError) as e:
        print(str(e),file=sys.stderr); sys.exit(1)
