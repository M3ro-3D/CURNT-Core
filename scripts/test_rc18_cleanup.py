"""Catalog and stylesheet consolidation regression checks."""
import ast
from pathlib import Path
from unittest.mock import patch
from curnt import web_i18n as i18n
from curnt.web_setup_view_impl import render_page


def test_catalog_keys_are_declared_once_per_catalog():
    root=Path(i18n.__file__).parent
    for name,var in [('web_setup_assets.py','EN_REPLACEMENTS'),('web_i18n.py','EN_MESSAGES')]:
        keys=set()
        for n in ast.parse((root/name).read_text()).body:
            d=None
            if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id==var for x in n.targets) and isinstance(n.value,ast.Dict):d=n.value
            if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and isinstance(n.value.func.value,ast.Name) and n.value.func.value.id==var and n.value.func.attr=='update' and len(n.value.args)==1 and isinstance(n.value.args[0],ast.Dict):d=n.value.args[0]
            if d is not None:
                for k in d.keys:
                    if isinstance(k,ast.Constant) and isinstance(k.value,str):
                        assert k.value not in keys,k.value
                        keys.add(k.value)


def test_german_plain_text_avoids_regex_without_changing_word_boundaries():
    with patch.object(i18n.re,'sub',wraps=i18n.re.sub) as sub:
        assert i18n.message('Raum und Musik','de')=='Raum und Musik'
        sub.assert_not_called()
        assert i18n.message('Overview Mode und MyOverview','de')=='Übersicht Mode und MyOverview'
        assert sub.call_count==1


def test_english_exact_lookup_and_dynamic_restart():
    with patch.object(i18n.re,'fullmatch',wraps=i18n.re.fullmatch) as match:
        assert i18n.message('Linke Taste','en')=='Left button'
        match.assert_not_called()
        assert i18n.message('Startet MoD vollständig neu. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar.','en')=='Restarts MoD completely. The device will briefly be unavailable.'
        assert match.call_count==1
    assert i18n.message('Revision 42 bestätigt','en')=='Revision 42 confirmed'
    assert i18n.message('Du kannst normal fortfahren. Falls Discovery im Netzwerk blockiert ist, bleibt die manuelle Verbindung später möglich.','en')=='You can continue normally. If network discovery is blocked, you can still connect manually later.'


def test_final_refresh_rules_are_present_once():
    source=Path(render_page.__code__.co_filename).read_text()
    for rule in ('.refresh-list{{border-top:1px solid var(--ink)}}','.priority-row.refresh-row{{border-bottom:0;padding:22px 0}}'):
        assert source.count(rule)==1
