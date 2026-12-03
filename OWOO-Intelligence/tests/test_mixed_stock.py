import numpy as np
import pandas as pd
from core.mixed_stock import FIXED,DAY,DIO,KI,MP,DIKO,UNKNOWN,GAP,physical_targets,_simulate,build_mixed
from core.sales_policy import actual_retail_sales,KIMHAE_ACTUAL_2026

def test_physical_anchors():
    assert [sum(x.get(k,0) for c,x in FIXED.items() if c.startswith('MAPSS03')) for k in (DIO,KI,MP)]==[6747,14075,10785]
    assert sum(sum(x.values()) for c,x in FIXED.items() if c.startswith('MAPSS08'))==13
    t,status=physical_targets('MAPTB32ZZZ000',680,{})
    assert t=={DIKO:32,UNKNOWN:648}
    assert 'ERP' in status
    assert physical_targets('MAPTB04ZZZ065',30,{})[0]=={DIKO:30}

def test_no_future_vendor_sale_and_conservation():
    a=pd.Timestamp('2026-01-01');b=a+pd.Timedelta(days=5);nan=np.nan
    events=[(a,'purchase','HQ','',DIO,100,nan,nan,10),(a,'transfer','HQ','SHOP','',50,nan,nan,nan),(a,'sale','SHOP','','',30,600,545,nan),(a+pd.Timedelta(days=1),'purchase','HQ','',MP,100,nan,nan,20),(a+pd.Timedelta(days=2),'transfer','HQ','SHOP','',100,nan,nan,nan),(a+pd.Timedelta(days=3),'sale','SHOP','','',40,800,727,nan)]
    bal,sold,gross,*_= _simulate(events,{},'HQ',a,b)
    assert sold[DIO]>=30 and sold[MP]<=40
    assert np.isclose(sum(sold.values()),70)
    assert np.isclose(sum(sum(x.values()) for x in bal.values()),130)
    assert np.isclose(sum(gross.values()),1400)
    assert all(v>=-1e-6 for x in bal.values() for v in x.values())

def test_inventory_shortage_not_allocated_to_known_supplier():
    a=pd.Timestamp('2026-01-01');nan=np.nan
    bal,sold,*_=_simulate([(a,'purchase','HQ','',DIO,5,nan,nan,10),(a,'sale','HQ','','',7,70,64,nan)],{},'HQ',a,a)
    assert sold[DIO]==5 and sold[GAP]==2 and bal['HQ'][DIO]==0

def test_fixed_vending_replaces_only_matching_manual_aggregate():
    a=pd.Timestamp('2026-01-01');b=pd.Timestamp('2026-11-30')
    s=pd.DataFrame({'거래일':[a,b,b,b],'창고명':['김해롯데','김해롯데','김해롯데','장암'],'품목명':['샴푸','김해 자판기','일반','샴푸'],'내부거래':[False]*4,'판매표시금액':[100,40000,200,300],'매출구분':['ERP']*4,'수량':[1]*4})
    d={'erp_sales':s,'sales':s,'manifest':pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':[a],'조회종료':[b]}),'blocked':set()}
    r=actual_retail_sales(d);x=r[r['매출구분'].eq('자판기 확정매출')]
    assert x['판매표시금액'].sum()==sum(KIMHAE_ACTUAL_2026.values())==8123500 and x['수량'].sum()==0
    assert r.loc[r['매출구분'].eq('ERP'),'판매표시금액'].sum()==600
    assert len(x)==11

def test_partial_coverage_keeps_manual():
    d={'erp_sales':pd.DataFrame({'거래일':[DAY],'창고명':['김해롯데'],'품목명':['김해 자판기'],'내부거래':[False],'판매표시금액':[40000]}),'sales':pd.DataFrame(),'manifest':pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':[DAY],'조회종료':[DAY]}),'blocked':set()}
    assert actual_retail_sales(d)['판매표시금액'].sum()==40000


def test_frozen_87cm_diko_physical_anchor():
    from core.mixed_stock import anchor_codes, PENDING
    code='MAPTB2311ZZZ087'
    assert code in anchor_codes()
    t,status=physical_targets(code,237,{})
    assert t=={DIKO:104,UNKNOWN:133}
    assert '일부 실사' in status
    assert physical_targets(code,80,{})[0]=={DIKO:104}
    assert '85cm' not in PENDING and '제이원' in PENDING
