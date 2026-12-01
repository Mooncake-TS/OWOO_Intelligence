import numpy as np
import pandas as pd
from core.store_performance import build_store_performance,mapping_options
from test_swimwear import fixture

def data():
    d,c=fixture()
    d['visitors']=pd.DataFrame([('영종도 수피',pd.Timestamp('2025-01-01'),100),('영종도 수피',pd.Timestamp('2026-01-01'),200),('영종도 스플래쉬베이',pd.Timestamp('2026-01-01'),50)],columns=['시설명','월','입장객수'])
    return d,c

def test_aggregate_candy_and_scope():
    d,c=data();s=d['sales'];r=build_store_performance(d,c,'2026-01-01','2026-01-31')
    assert r['total']['수량']==24
    assert r['total']['공급가액']==244000
    assert r['candy_qty']==1000
    assert r['stores']['공급가액'].sum()==r['categories']['공급가액'].sum()==r['monthly']['매출'].sum()==244000
    assert r['total']['수량']==r['stores']['수량'].sum()==r['categories']['수량'].sum()
    q=build_store_performance(d,c,'2026-01-01','2026-01-31',exclude_candy=False)
    assert q['total']['수량']==1024 and q['total']['공급가액']==244000
    pd.testing.assert_frame_equal(d['sales'],s)

def test_efficiency_is_matched_and_bridge_balances():
    d,c=data();r=build_store_performance(d,c,'2026-01-01','2026-01-31');e=r['efficiency']
    assert e['비교개월']==1 and e['비교금년입장객']==200 and e['비교전년입장객']==100
    assert e['입장객']==250 and e['대응매출']==244000
    assert np.isclose(e['매출증감'],e['입장객효과']+e['판매효율효과'])
    assert e['비교금년매출']==164000
    assert e['비교전년매출']==70000

def test_partial_month_and_duplicate_visitors():
    d,c=data();r=build_store_performance(d,c,'2026-01-02','2026-01-31');assert r['efficiency']['효율개월']==0
    d['visitors']=pd.concat([d['visitors'],d['visitors'].iloc[[1]]],ignore_index=True);r=build_store_performance(d,c,'2026-01-01','2026-01-31');assert r['detail']['영종도 수피']['efficiency']['효율개월']==0
    r=build_store_performance(d,c,'2026-01-01','2026-02-28');assert not r['complete'] and r['monthly'].query('월=="2026-02"')['매출'].isna().all()

def test_partial_amount_and_strict_mode():
    d,c=data();d['sales'].loc[0,'공급가액']=np.nan
    a=build_store_performance(d,c,'2026-01-01','2026-01-31');b=build_store_performance(d,c,'2026-01-01','2026-01-31',strict=True)
    assert a['efficiency']['효율잠정개월']==1 and a['efficiency']['비교잠정개월']==1
    assert b['efficiency']['효율개월']==1 and b['efficiency']['비교개월']==0
    assert a['total']['공급가액']==b['total']['공급가액']

def test_explicit_candy_code_and_no_duplicate_denominator():
    d,c=data();m=d['master'];s=d['sales'];m.loc[m['품목코드'].eq('g'),['품목코드','소분류']]=['ROLY001ZZZ002','기타용품'];s.loc[s['연결품목코드'].eq('g'),['연결품목코드','소분류']]=['ROLY001ZZZ002','기타용품']
    r=build_store_performance(d,c,'2026-01-01','2026-01-31',visitor_map={'영종도 수피':'영종도 수피','인스파이어 스플래시베이':'영종도 수피'});assert r['total']['수량']==24 and not r['mapping'] and r['efficiency']['효율개월']==0

def test_missing_visitors_and_no_store_selection():
    d,c=data();d['visitors']=pd.DataFrame();r=build_store_performance(d,c,'2026-01-01','2026-01-31');assert r['total']['수량']==24 and r['efficiency']['효율개월']==0
    r=build_store_performance(d,c,'2026-01-01','2026-01-31',stores=[]);assert r['total']['수량']==0 and r['efficiency']['효율개월']==0
