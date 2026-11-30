"""Edition is a release property, not a writable UI configuration option."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def edition_at(root: Path) -> str:
    marker = Path(root) / 'EDITION'
    if not marker.exists():
        return 'full'  # legacy CURNT releases
    value = marker.read_text(encoding='utf-8').strip()
    if value not in {'full', 'core'}:
        raise ValueError('Ungültige CURNT-Edition')
    return value

def is_core() -> bool:
    return edition_at(ROOT) == 'core'
