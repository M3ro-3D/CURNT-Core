from __future__ import annotations


def key_hex(value) -> str:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex().lower()
    return str(value or "").strip().lower().removeprefix("0x")


def is_full_public_key(value) -> bool:
    key=key_hex(value)
    return len(key) == 64 and all(ch in "0123456789abcdef" for ch in key)


def contact_cache(raw) -> list[dict]:
    """Normalize meshcore_py CONTACTS or persisted contact lists."""
    out=[]
    if isinstance(raw, list):
        items=[(str(x.get("public_key", "")) if isinstance(x, dict) else "", x) for x in raw]
    elif isinstance(raw, dict):
        items=list(raw.items())
    else:
        items=[]
    for key, contact in items:
        if not isinstance(contact, dict):
            continue
        public_key=key_hex(contact.get("public_key") or key)
        if not is_full_public_key(public_key):
            continue
        name=str(contact.get("adv_name") or contact.get("name") or "").strip()
        out.append({"public_key":public_key,"name":name or public_key[:12]})
    return out


def resolve_contact(contacts, prefix: str) -> dict:
    p=key_hex(prefix)
    if not p:
        return {"public_key":"","name":"Unbekannt"}
    normalized=contact_cache(contacts)
    matches=[c for c in normalized if c["public_key"].startswith(p)]
    if len(matches)==1:
        return matches[0]
    return {"public_key":"","name":p[:12]}
