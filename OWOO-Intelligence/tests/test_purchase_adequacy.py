import numpy as np
import pandas as pd
from core.purchase_adequacy import review

def fixture():
    m=pd.DataFrame({'품목코드':['a','b','c'],'품목명':['신발 [230]','신발 [240]','수경'],'모델번호':['M','M','C'],'SIZE':['230','240',''],'대분류':['스킨슈즈','스킨슈즈','수경'],'소분류':['230','240','성인']})
    p=pd.DataFrame([('a','2025-01-10',10,100,False),('a','2026-01-10',20,240,False),('b','2026-01-10',10,80,False),('c','2026-01-10',10,100,False)],columns=['연결품목코드','거래일','수량','공급가액','내부거래']);p['거래일']=pd.to_datetime(p['거래일']);p['원가검토']=False
    s=pd.DataFrame([('a','2025-02-10',10,300,False),('a','2026-01-10',5,150,False),('b','2026-01-10',5,150,False),('c','2025-02-10',4,80,False),('a','2025-02-11',100,1000,True)],columns=['연결품목코드','거래일','수량','공급가액','내부거래']);s['거래일']=pd.to_datetime(s['거래일'])
    t=pd.DataFrame([('a','2025-12-31',5),('b','2025-12-31',0),('c','2025-12-31',0),('a','2026-01-31',20),('b','2026-01-31',5),('c','2026-01-31',10)],columns=['품목코드','기준일','합계']);t['기준일']=pd.to_datetime(t['기준일']);st=t.rename(columns={'합계':'재고수량'}).assign(창고명='본사')
    mf=pd.DataFrame({'자료':['매입현황','판매현황','자가사용','폐기현황','창고이동'],'상태':'읽음','조회시작':pd.Timestamp('2025-01-01'),'조회종료':pd.Timestamp('2026-01-31')})
    return dict(master=m,purchase=p,sales=s,stock_totals=t,stock=st,transfer=pd.DataFrame(),self_use=pd.DataFrame(),disposal=pd.DataFrame(),manifest=mf,blocked=set())

def test_category_forecast_and_flow():
    d=fixture();r=review(d,{},'2026-01-01','2026-01-31',1,10,20);c=r['categories'].set_index('대분류').loc['스킨슈즈'];assert c['매입수량']==30 and c['판매수량']==10 and c['재고수량']==25
    assert c['예상수요']==10 and c['목표재고']==11 and c['평가']=='과잉 의심'
    assert np.isclose(c['단가증감률'],.2) and c['비교수량']==20
    f=r['flow'].set_index('대분류').loc['스킨슈즈'];assert f['수불차이']==0
    assert r['models'].query('모델키=="M"').iloc[0]['상품']=='신발'

def test_no_future_stock_or_demand():
    d=fixture();r=review(d,{},'2025-01-01','2025-01-31',1);assert pd.isna(r['day']);assert r['categories']['평가'].eq('판단 보류').all()
    r=review(d,{},'2026-01-01','2026-01-31',1);assert r['categories']['예상수요'].sum()==14

def test_missing_month_and_negative_position_hold():
    d=fixture();d['stock'].loc[d['stock']['품목코드'].eq('a')&d['stock']['기준일'].eq(pd.Timestamp('2026-01-31')),'재고수량']=-20
    r=review(d,{},'2026-01-01','2026-01-31',1);assert r['categories'].set_index('대분류').loc['스킨슈즈','평가']=='판단 보류'
    d=fixture();d['manifest'].loc[d['manifest']['자료'].eq('판매현황'),'조회시작']=pd.Timestamp('2026-01-01');r=review(d,{},'2026-01-01','2026-01-31',1);assert r['categories']['예상수요'].isna().all()

def test_absent_snapshot_item_and_unknown_cost():
    d=fixture();d['stock_totals']=d['stock_totals'].loc[~(d['stock_totals']['품목코드'].eq('b')&d['stock_totals']['기준일'].eq(pd.Timestamp('2026-01-31')))];r=review(d,{},'2026-01-01','2026-01-31',1);assert r['categories'].set_index('대분류').loc['스킨슈즈','평가']=='판단 보류'
    d=fixture();d['purchase'].loc[d['purchase']['연결품목코드'].eq('b'),'원가검토']=True;r=review(d,{},'2026-01-01','2026-01-31',1);c=r['categories'].set_index('대분류').loc['스킨슈즈'];assert c['미평가수량']==5 and pd.isna(c['초과원가'])
