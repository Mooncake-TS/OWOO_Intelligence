"""Run the actual app cache function body, including when old modules are resident."""
import ast
import inspect
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from test_supplier_flow import fixture
from core.analysis_scope_v321 import analysis_scopes
from core.supplier_flow_v321 import build_flow


def test_app_callback_uses_versioned_modules():
    root=Path(__file__).resolve().parents[1]
    source=(root/'intelligence_screen.py').read_text(encoding='utf-8')
    tree=ast.parse(source)
    func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='flow_cached')
    func.decorator_list=[]
    ns={}
    exec(compile(ast.Module(body=[func],type_ignores=[]),str(root/'intelligence_screen.py'),'exec'),ns)
    assert 'grouped_scope' in inspect.signature(build_flow).parameters
    d=fixture();cfg={'hq_warehouse':'본사'}
    scopes=analysis_scopes(d['purchase'],d['master'],cfg)
    integrated=next(k for k,v in scopes.items() if v['kind']=='product')
    def old_build_flow(d,cfg,partner,a,b,exclude_candy=True,decision=False):
        raise AssertionError('Old module must not be called')
    with patch.dict('sys.modules',{'core.supplier_flow':SimpleNamespace(build_flow=old_build_flow)}):
        for name,expected in [('가',4),(integrated,30)]:
            r=ns['flow_cached']('3.2.1',name,'2026-08-01','2026-08-31',True,d,cfg)
            assert r['totals']['매입수량']==expected
    assert any(isinstance(n,ast.ImportFrom) and n.module=='core.flow_view_v321' and any(a.name=='render' for a in n.names) for n in ast.walk(tree))
    view=(root/'core'/'flow_view_v321.py').read_text(encoding='utf-8')
    assert '거래처 / 통합상품 선택' in view and 'from .analysis_scope_v321 import analysis_scopes' in view
