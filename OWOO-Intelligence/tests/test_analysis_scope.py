from core.analysis_scope import analysis_scopes
from core.supplier_flow import build_flow
from test_supplier_flow import fixture
import pandas as pd


def test_disjoint_groups_and_totals():
    d=fixture();cfg={'hq_warehouse':'본사'};sc=analysis_scopes(d['purchase'],d['master'],cfg)
    shared=next(k for k,v in sc.items() if v['kind']=='product')
    assert sc[shared]['codes']=={'A'} and sc['가']['codes']=={'B','C'}
    flows=[build_flow(d,cfg,k,'2026-08-01','2026-08-31',decision=True,grouped_scope=True) for k in (shared,'가')]
    assert [r['totals']['매입수량'] for r in flows]==[30,4]
    assert [r['totals']['판매수량'] for r in flows]==[6,2]
    assert [r['totals']['재고수량'] for r in flows]==[10,2]
    assert flows[1]['excluded_purchase_amount']==100
    assert sum(r['totals']['매입금액'] for r in flows)==480


def test_internal_shared_and_aliases():
    d=fixture();p=d['purchase'].copy();p.loc[p['거래처통합명']=='나','거래처통합명']='영우 총판'
    sc=analysis_scopes(p,d['master'],{'internal_partners':['영우_총판']})
    assert next(v for v in sc.values() if v['kind']=='internal_shared')['codes']=={'A'}
    p.loc[p['거래처통합명']=='영우 총판','거래처통합명']='(주)가'
    sc=analysis_scopes(p,d['master'],{});assert len(sc)==1 and next(iter(sc.values()))['codes']=={'A','B','C'}
