#!/usr/bin/env python3
"""Regression for the real /save crash seen on CURNT1 in rc57."""
from __future__ import annotations
import ast
from pathlib import Path
import curnt.web_post_system as wps

# 1. Structural guard: a function-local import must not shadow a module import.
for path in Path('curnt').glob('web_post*.py'):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    module_imports = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            module_imports.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            module_imports.update(alias.asname or alias.name.split('.')[0] for alias in node.names)
    for func in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
        for node in ast.walk(func):
            if isinstance(node, ast.ImportFrom):
                names = [alias.asname or alias.name for alias in node.names]
            elif isinstance(node, ast.Import):
                names = [alias.asname or alias.name.split('.')[0] for alias in node.names]
            else:
                continue
            shadow = module_imports.intersection(names)
            assert not shadow, f'{path}:{node.lineno}: local import shadows module import in {func.name}: {sorted(shadow)}'

# 2. Exercise the actual /save branch, not merge_scopes.  We deliberately stop
# immediately after device_context; rc57 died before this call with UnboundLocalError.
class StopAfterDeviceContext(RuntimeError): pass
class FakeStore:
    def local_role(self): return 'active'
class FakeSelf:
    path = '/save'
    def action_redirect(self, *a, **kw): raise AssertionError('unexpected redirect')
class FakeSession: username = 'tester'

called = []
def fake_device_context(config_path, base_data, device_id):
    called.append((config_path, base_data, device_id))
    raise StopAfterDeviceContext

orig = {name:getattr(wps,name) for name in ('store_for','read_private','ensure_local','device_context')}
try:
    wps.store_for = lambda path: FakeStore()
    wps.read_private = lambda: {'sentinel': True}
    class Identity: device_id='device-test'
    wps.ensure_local = lambda store, base: (Identity(), None, None, None)
    wps.device_context = fake_device_context
    try:
        wps.handle_system_post(FakeSelf(), {'current_device_id':['device-test'], 'return_page':['display']}, FakeSession())
    except StopAfterDeviceContext:
        pass
    else:
        raise AssertionError('/save did not reach device_context')
finally:
    for name,value in orig.items(): setattr(wps,name,value)

assert called and called[0][2] == 'device-test'
print('rc58 real /save handler + import-shadow audit: OK')
