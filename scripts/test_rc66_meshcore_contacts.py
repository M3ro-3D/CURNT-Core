#!/usr/bin/env python3
from curnt.modules.meshcoretastic.contacts import contact_cache, resolve_contact, is_full_public_key

full = 'd68e6f670003' + 'ab' * 26
raw = {full: {'public_key': full, 'adv_name': 'Alice'}}
cache = contact_cache(raw)
assert cache == [{'public_key': full, 'name': 'Alice'}]
assert resolve_contact(cache, 'd68e6f670003')['name'] == 'Alice'
assert resolve_contact(cache, full)['name'] == 'Alice'
assert is_full_public_key(full)
assert not is_full_public_key('d68e6f670003')
# Prefixes must never masquerade as complete keys in the persistent cache.
assert contact_cache([{'public_key':'d68e6f670003','name':'Wrong'}]) == []
print('rc66 MeshCore contact contract: ok')
