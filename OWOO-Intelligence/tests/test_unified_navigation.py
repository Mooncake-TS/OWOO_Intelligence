import ast
from pathlib import Path
from core.unified_navigation import THEME, INTEL, LEGACY, GROUPS, screen_file
ROOT = Path(__file__).resolve().parents[1]

def source(name):
    return ast.parse((ROOT/name).read_text(encoding='utf-8'))

def test_every_theme_screen_is_guarded_and_addressable():
    tree=source('theme_screen.py')
    actual={n.test.comparators[0].value for n in tree.body if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='SELECTED_SCREEN'}
    assert actual==set(THEME)
    assert all(screen_file(next(iter(GROUPS)), s)=='theme_screen.py' for s in THEME)

def test_every_intelligence_screen_has_a_route():
    tree=source('intelligence_screen.py'); actual=set()
    for n in ast.walk(tree):
        if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='menu':
            for x in n.test.comparators:
                if isinstance(x,ast.Constant): actual.add(x.value)
                elif isinstance(x,(ast.List,ast.Tuple)):actual.update(v.value for v in x.elts if isinstance(v,ast.Constant))
    # Settings is the final else branch.
    assert set(INTEL+LEGACY)-{'설정 및 개발계획'}<=actual
    for group in list(GROUPS)[1:]:
        assert all(screen_file(group,s)=='intelligence_screen.py' for s in GROUPS[group])

def test_one_page_config_and_common_cache():
    for name in ['theme_screen.py','intelligence_screen.py']:
        s=(ROOT/name).read_text(encoding='utf-8')
        assert 'st.set_page_config' not in s and 'core.shared_runtime import' in s and 'make_revision(' in s
    assert (ROOT/'app.py').read_text(encoding='utf-8').count('st.set_page_config')==1
    assert 'st.tabs(' not in (ROOT/'theme_screen.py').read_text(encoding='utf-8')
