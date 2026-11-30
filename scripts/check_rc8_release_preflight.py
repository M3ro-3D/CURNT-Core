#!/usr/bin/env python3
"""Read-only rc8 release integrity preflight; not a device installation test."""
from pathlib import Path
import argparse
import re
import sys


def check(root: Path) -> list[str]:
    errors = []
    installer = root / 'scripts' / 'install.sh'
    if not installer.is_file():
        return ['scripts/install.sh missing']
    source = installer.read_text(encoding='utf-8')
    unit_names = re.findall(r'for unit in ([^;]+); do\s+target="/etc/systemd/system/\$\{unit\}"', source)
    if len(unit_names) != 1:
        errors.append('cannot identify installer systemd unit list')
    else:
        for unit in unit_names[0].split():
            if (root / "EDITION").is_file() and (root / "EDITION").read_text().strip() == "core" and unit in {"curnt-splash.service", "curnt-lighting.service", "curnt-bluetooth-prepare.service", "curnt-multi-node.service", "curnt-satellite-update.path", "curnt-satellite-update.service"}:
                continue
            path = root / 'systemd' / unit
            if not path.is_file():
                errors.append(f'missing installed systemd unit: {unit}')
                continue
            data = path.read_text(encoding='utf-8')
            for match in re.finditer(r'^\s*(?:ExecStart|ExecStartPre|ExecStop|ExecReload)\s*=\s*([^\n]+)', data, re.M):
                command = match.group(1).strip().lstrip('-+!@')
                # Only check static, repo-owned script paths, not dynamic shell commands.
                for script in re.findall(r'/opt/curnt/(scripts/[A-Za-z0-9_./-]+)', command):
                    if not (root / script).is_file():
                        errors.append(f'{unit}: missing executable target {script}')
    for path in ['scripts/upgrade_existing.sh', 'requirements.txt', 'curnt/web_http.py', 'curnt/web_post.py']:
        if not (root / path).is_file():
            errors.append(f'missing release component: {path}')
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', nargs='?', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = check(args.root)
    for error in errors:
        print('FAIL:', error, file=sys.stderr)
    if errors:
        return 1
    print('PASS: static release integrity (not a systemd start or hardware test)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
