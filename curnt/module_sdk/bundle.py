from __future__ import annotations

import base64
import binascii
import re
from pathlib import PurePosixPath

HEADER_V1 = "CURNT_MODULE_BUNDLE_V1"
HEADER_V2 = "CURNT_MODULE_BUNDLE_V2"
HEADER = HEADER_V1  # Backward-compatible public alias.
TEXT_FILE_MARKER = re.compile(r"^---FILE: ([A-Za-z0-9_./-]+)---$")
BASE64_FILE_MARKER = re.compile(r"^---FILE-BASE64: ([A-Za-z0-9_./-]+)---$")
MAX_FILES = 20
MAX_TOTAL_BYTES = 512_000
MAX_ENCODED_TEXT_BYTES = 1_500_000


def _validated_name(name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or len(path.parts) > 4:
        raise ValueError(f"Unzulässiger Dateipfad: {name}")
    return name


def parse_text_bundle(text: str) -> dict[str, bytes]:
    if len(text.encode("utf-8")) > MAX_ENCODED_TEXT_BYTES:
        raise ValueError("Das Textmodul ist zu groß.")
    normalized = text.replace("\r\n", "\n").strip()
    first_line = normalized.split("\n", 1)[0]
    if first_line not in {HEADER_V1, HEADER_V2}:
        raise ValueError(f"Textimport muss mit {HEADER_V1} oder {HEADER_V2} beginnen.")

    sections: dict[str, tuple[str, list[str]]] = {}
    current: str | None = None
    current_mode = "text"

    for line in normalized.split("\n")[1:]:
        text_match = TEXT_FILE_MARKER.match(line)
        base64_match = BASE64_FILE_MARKER.match(line)
        if text_match or base64_match:
            if base64_match and first_line == HEADER_V1:
                raise ValueError(f"FILE-BASE64 ist nur in {HEADER_V2} erlaubt.")
            name = _validated_name((text_match or base64_match).group(1))
            if name in sections:
                raise ValueError(f"Datei doppelt enthalten: {name}")
            if len(sections) >= MAX_FILES:
                raise ValueError("Das Modul enthält zu viele Dateien.")
            current_mode = "base64" if base64_match else "text"
            sections[name] = (current_mode, [])
            current = name
            continue
        if current is None:
            if line.strip():
                raise ValueError("Inhalt außerhalb eines FILE-Abschnitts.")
            continue
        sections[current][1].append(line)

    result: dict[str, bytes] = {}
    for name, (mode, lines) in sections.items():
        if mode == "text":
            result[name] = ("\n".join(lines).rstrip("\n") + "\n").encode("utf-8")
            continue
        encoded = "".join(part.strip() for part in lines)
        if not encoded:
            result[name] = b""
            continue
        try:
            result[name] = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError(f"Ungültige Base64-Daten für {name}.") from error

    if sum(map(len, result.values())) > MAX_TOTAL_BYTES:
        raise ValueError("Das Textmodul ist entpackt größer als 512 KB.")
    if "module.toml" not in result:
        raise ValueError("module.toml fehlt.")
    return result


def _is_text_file(content: bytes) -> bool:
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return b"\x00" not in content


def create_text_bundle(files: dict[str, bytes]) -> str:
    """Create the smallest compatible text bundle.

    Pure UTF-8 modules stay V1. If any binary file is present, V2 is emitted and
    binary sections use FILE-BASE64. This keeps existing text-only modules and
    examples byte-for-byte compatible in spirit while allowing PNG and other
    local assets to travel in a complete text bundle.
    """
    for name in files:
        _validated_name(name)
    if len(files) > MAX_FILES:
        raise ValueError("Das Modul enthält zu viele Dateien.")
    if sum(map(len, files.values())) > MAX_TOTAL_BYTES:
        raise ValueError("Das Textmodul ist entpackt größer als 512 KB.")

    binary_names = {name for name, content in files.items() if not _is_text_file(content)}
    header = HEADER_V2 if binary_names else HEADER_V1
    parts = [header]
    for name in sorted(files):
        content = files[name]
        if name in binary_names:
            parts.append(f"---FILE-BASE64: {name}---")
            encoded = base64.b64encode(content).decode("ascii")
            parts.extend(encoded[i : i + 76] for i in range(0, len(encoded), 76))
        else:
            parts.append(f"---FILE: {name}---")
            parts.append(content.decode("utf-8").rstrip("\n"))
    return "\n".join(parts) + "\n"
