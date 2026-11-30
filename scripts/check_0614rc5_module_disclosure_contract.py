from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
client=(root/'curnt/web_setup_client.py').read_text()
i18n=(root/'curnt/web_i18n.py').read_text()
assert 'data-auto-foreground="{module_id}"' in view
assert 'data-auto-foreground-dependent="{module_id}"' in view
assert 'name="module_auto_foreground_{module_id}"' in view
assert 'name="module_visibility_minutes_{module_id}"' in view
assert 'name="module_refresh_minutes_{module_id}"' in view
assert '<h3>Inhalt</h3>' in view and '<h3>Verhalten</h3>' in view
assert 'function setupAutoForegroundDisclosure()' in client
assert "el.hidden=!toggle.checked" in client
assert '"Inhalt": "Content"' in i18n
print('0.6.14rc5 module disclosure contract: OK')
