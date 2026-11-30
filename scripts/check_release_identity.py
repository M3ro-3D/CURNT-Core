#!/usr/bin/env python3
"""Side-effect-free release identity validation before installation touches the host."""
import ast
from pathlib import Path
import sys


def check(root: Path) -> list[str]:
    problems = []
    try:
        version = (root / 'VERSION').read_text(encoding='utf-8').strip()
        if not version or '\n' in version or '\r' in version:
            problems.append('VERSION is empty or multiline')
        tree = ast.parse((root / 'curnt/version.py').read_text(encoding='utf-8'))
        values = [node.value.value for node in tree.body
                  if isinstance(node, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == 'VERSION' for t in node.targets)
                  and isinstance(node.value, ast.Constant)
                  and isinstance(node.value.value, str)]
        if len(values) != 1:
            problems.append('curnt/version.py must declare exactly one literal VERSION')
        elif values[0] != version:
            problems.append(f'release version mismatch: VERSION={version!r}, python={values[0]!r}')
    except (OSError, SyntaxError, UnicodeError) as exc:
        problems.append(f'release identity unreadable: {exc}')
    return problems


if __name__ == '__main__':
    failures = check(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
    for failure in failures:
        print('[FEHLER] ' + failure, file=sys.stderr)
    sys.exit(bool(failures))
