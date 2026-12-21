"""Build a device-specific Tufty app archive from Master-owned Badgeware settings.

Only explicitly enabled apps are included. Connection credentials are deliberately
managed separately by the existing device setup page so NFC/user edits survive updates.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from curnt.services import badgeware

ASSET_ROOT = Path(__file__).resolve().parents[2] / 'tufty_badgeware'
APP_LABELS = {
    'curnt_music': 'MUSIC REMOTE',
    'curnt_print': 'PRINT MONITOR',
    'curnt_room': 'ROOM CONTROL',
    'curnt_timer': 'TIMER',
    'curnt_hub': 'CURNT HUB',
    'curnt_av': 'AV',
}
FONT_OTA_PATH = "system/assets/fonts/CURNT-Sora-Medium.af"
FONT_USB_PATH = "assets/fonts/CURNT-Sora-Medium.af"
MAX_ARCHIVE_FILE_BYTES = 512 * 1024  # A single app file should never approach this size.


def enabled_apps(doc: dict, key: str) -> tuple[str, ...]:
    """Use the same persisted toggles as the individual application pages."""
    item = badgeware.entries(doc).get(key)
    if item is None:
        raise ValueError('Badgeware-Gerät nicht gefunden.')
    # Legacy's historical fields reside at the document root, not under badgeware.
    cfg = doc if key == 'legacy' else item
    selected = []
    if item.get('application') == 'curnt_music':
        selected.append('curnt_music')
    if cfg.get('print_enabled') is True:
        selected.append('curnt_print')
    if cfg.get('room_enabled') is True:
        selected.append('curnt_room')
    if cfg.get('timer_enabled', False) is True:
        selected.append('curnt_timer')
    if 'curnt_timer' in selected and len(selected) > 1:
        selected.append('curnt_hub')
    if badgeware.hardware_type(item) in ('presto','android'):
        from curnt.services.av import enabled
        if enabled(doc,key,item):selected.append('curnt_av')
    return tuple(selected)


def archive_for_device(config_path: Path, key: str, *, source_root: Path = ASSET_ROOT) -> bytes:
    """Return a fresh, credential-free ZIP; never cache it between devices."""
    doc = badgeware.load(config_path)
    apps = enabled_apps(doc, key)
    if not apps:
        raise ValueError('Für dieses Tufty-Gerät ist noch keine Anwendung aktiviert.')

    paths = [
        source_root / 'curnt_tufty_ui.py',
        source_root / 'curnt_nfc_context.py',
        source_root / 'curnt_power.py',
        source_root / 'curnt_power_boot.py',
        source_root / 'curnt_tls_client.py',
        source_root / 'curnt_tufty_ota.py',
        source_root / 'curnt_tufty_release.txt',
        source_root / 'apps/curnt_update/__init__.py',
        source_root / 'apps/curnt_update/icon.png',
        source_root / 'ICON-LICENSE.txt',
        source_root / 'LICENSE',
        source_root / FONT_OTA_PATH,
        source_root / 'licenses/Sora-OFL.txt',
    ]
    for app in apps:
        directory = source_root / 'apps' / app
        if not directory.is_dir():
            raise FileNotFoundError('Tufty-Anwendung fehlt im CURNT-Installationspaket: ' + app)
        for path in sorted(directory.rglob('*')):
            if path.is_symlink():
                raise ValueError('Ungueltige Tufty-Paketdatei: ' + path.name)
            if path.is_file() and path.suffix not in ('.pyc', '.pyo') and '__pycache__' not in path.parts:
                paths.append(path)

    readme = ('CURNT Tufty — device application package\n\nEnabled apps:\n' + ''.join(' - ' + APP_LABELS[app] + '\n' for app in apps) + '\n' + (source_root / 'INSTALLATION.md').read_text(encoding='utf-8') + '\nThis package contains no credentials. Disabled app folders already on the device are not removed automatically.\n')
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        readme_info = zipfile.ZipInfo('README-INSTALL.txt', date_time=(2020, 1, 1, 0, 0, 0))
        readme_info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(readme_info, readme)
        for path in paths:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ARCHIVE_FILE_BYTES:
                raise ValueError('Ungueltige Tufty-Paketdatei: ' + path.name)
            # Only fixed source tree assets are ever eligible, never user-supplied paths.
            relative = path.relative_to(source_root).as_posix()
            if relative == FONT_OTA_PATH:
                relative = FONT_USB_PATH
            info = zipfile.ZipInfo(relative, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 << 16)
            z.writestr(info, path.read_bytes())
    return output.getvalue()
