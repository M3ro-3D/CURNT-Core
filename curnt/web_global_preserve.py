"""Conservatively retain global TOML roots not emitted by the web generator.

Unknown roots are preserved as source text; known roots remain generated.
"""
from __future__ import annotations

import re
import tomllib
from curnt.gen2.config_partition import NON_GLOBAL_ROOTS, global_toml_only

_HEADER = re.compile(r'^\s*\[\[?\s*(?:"([^"]+)"|\'([^\']+)\'|([^\.\]\s]+))')
_KEY = re.compile(r'^\s*(?:"([^"]+)"|\'([^\']+)\'|([A-Za-z0-9_-]+))\s*=')


def preserve_unknown_global_sections(existing_text: str, generated_text: str) -> str:
    generated_global = global_toml_only(generated_text)
    existing = tomllib.loads(existing_text) if existing_text.strip() else {}
    generated = tomllib.loads(generated_global)
    unknown = set(existing) - set(generated) - NON_GLOBAL_ROOTS
    if not unknown:
        return generated_global

    # TOML allows both top-level scalar keys and table/array-of-table roots.
    # Preserve complete table blocks, including nested tables, without rewriting
    # their values. Preserve only unknown top-level scalar assignments.
    preserved: list[str] = []
    scalars: list[str] = []
    current_root: str | None = None
    lines = existing_text.splitlines(keepends=True)
    index = 0
    while index < len(lines):
        line = lines[index]
        heading = _HEADER.match(line)
        if heading:
            current_root = next(value for value in heading.groups() if value is not None)
        if current_root in unknown:
            preserved.append(line)
            index += 1
            continue
        if current_root is None:
            key = _KEY.match(line)
            if key and next(value for value in key.groups() if value is not None) in unknown:
                # A top-level TOML value may span several lines (arrays,
                # inline tables, multiline strings). Keep the complete value,
                # not just its first line, or the generated file is corrupted.
                statement = line
                while True:
                    try:
                        tomllib.loads(statement)
                        break
                    except tomllib.TOMLDecodeError:
                        index += 1
                        if index >= len(lines) or _HEADER.match(lines[index]):
                            raise ValueError("Unvollständiger unbekannter TOML-Wert")
                        statement += lines[index]
                scalars.append(statement)
        index += 1
    if scalars:
        generated_global = "".join(scalars) + "\n" + generated_global
    if preserved:
        generated_global = generated_global.rstrip('\n') + '\n\n' + ''.join(preserved).lstrip('\n')
        if not generated_global.endswith('\n'):
            generated_global += '\n'
    tomllib.loads(generated_global)
    return generated_global
