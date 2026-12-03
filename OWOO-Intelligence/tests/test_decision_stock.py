import pandas as pd
from core.decision_stock import corrected_snapshot,purchase_guidance
from core.mixed_stock import DAY
from core.supplier_flow import build_flow
from test_supplier_flow import fixture

def test_overlay_readonly_and_date():
    stock=pd.DataFrame({'기준일':[DAY]*3,'품목코드':['MAPSS03ZZZ220','MAPSS03ZZZ220','MAPTB2311ZZZ087'],'창고명':['HQ','SHOP','HQ'],'재고수량':[1400.,20.,237.]})
    out,detail=corrected_snapshot(stock,DAY,'HQ')
    assert stock.iloc[0]['재고수량']==1400
    assert out.loc[(out['품목코드']=='MAPSS03ZZZ220')&(out['창고명']=='HQ'),'재고수량'].sum()==1524
    assert out.loc[out['창고명']=='SHOP','재고수량'].sum()==20
    assert out.loc[out['품목코드']=='MAPTB2311ZZZ087','재고수량'].sum()==237
    assert detail.loc[(detail['품목코드']=='MAPTB2311ZZZ087')&(detail['거래처']=='주식회사 디코랜드'),'본사 수량'].iloc[0]==104
    assert corrected_snapshot(stock,DAY-pd.Timedelta(days=1),'HQ')[0].equals(stock)

def test_same_scope_flow():
    d=fixture();r=build_flow(d,{'hq_warehouse':'본사'},'가','2026-08-01','2026-08-31',decision=True)
    assert r['totals']['매입수량']==34 and r['own_purchase_qty']==14
    assert r['totals']['판매수량']==8 and r['totals']['재고수량']==12
    assert r['decision_scope'] and r['models']['매입수량'].sum()==34

def test_guidance_seasonal_gap():
    master=pd.DataFrame({'품목코드':['A'],'대분류':['튜브']})
    sales=pd.DataFrame({'거래일':pd.date_range('2025-01-01',periods=23,freq='MS'),'연결품목코드':['A']*23,'창고명':['SHOP']*23,'내부거래':[False]*23,'수량':[10]*23})
    stock=pd.DataFrame({'품목코드':['A'],'창고명':['HQ'],'재고수량':[50.]})
    mf=pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':[pd.Timestamp('2025-01-01')],'조회종료':[DAY]})
    q=purchase_guidance(sales,stock,master,mf,set(),DAY,{'hq_warehouse':'HQ'},{'A'}).iloc[0]
    assert q['내년 예상수요']==120 and q['연말 이월 전망']==40 and q['내년 추가 필요량']==80
