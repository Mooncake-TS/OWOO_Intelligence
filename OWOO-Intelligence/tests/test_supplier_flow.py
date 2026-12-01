import pandas as pd
import numpy as np
from core.supplier_flow import build_flow

def fixture():
    day=pd.Timestamp('2026-08-31')
    master=pd.DataFrame({'품목코드':['A','B','C'],'품목명':['신발','수경','사탕'],'모델번호':['M1','M2','M3'],'소분류':['신발','수경','사탕']})
    p=pd.DataFrame([['A','가',10,100,False],['A','나',20,300,False],['B','가',4,80,False],['C','가',100,100,False],['B','가',2,200,True]],columns=['연결품목코드','거래처통합명','수량','공급가액','원가검토']);p['거래일']=pd.to_datetime(['2026-08-01']*4+['2026-09-01'])
    s=pd.DataFrame([['A','매장1',6,120,False],['A','매장2',3,60,True],['B','매장2',2,60,False],['C','매장1',70,70,False]],columns=['연결품목코드','창고명','수량','공급가액','내부거래']);s['거래일']=pd.Timestamp('2026-08-10')
    t=pd.DataFrame([['A','본사','매장1',8],['A','매장1','매장2',2]],columns=['연결품목코드','출고창고명','입고창고명','수량']);t['거래일']=pd.Timestamp('2026-08-05')
    stock=pd.DataFrame([['A','본사',7],['A','매장1',3],['B','매장2',2]],columns=['품목코드','창고명','재고수량']);stock['기준일']=day
    totals=pd.DataFrame({'품목코드':['A','B'],'기준일':[day,day],'합계':[10,2]})
    mf=pd.DataFrame({'자료':['매입현황','판매현황','창고이동'],'상태':['읽음']*3,'조회시작':[pd.Timestamp('2026-08-01')]*3,'조회종료':[day]*3})
    return dict(master=master,purchase=p,sales=s,transfer=t,stock=stock,stock_totals=totals,manifest=mf,blocked=set())

def test_flow_cohort_and_value():
    d=fixture();r=build_flow(d,{'hq_warehouse':'본사'},'가','2026-08-01','2026-08-31');t=r['totals']
    assert (t['매입수량'],t['판매수량'],t['재고수량'])==(14,8,12)
    assert t['참고재고금액']==140 and t['매입금액']==180 and t['판매금액']==180
    assert r['shared']==1 and r['codes']==2 and r['moves']['수량'].sum()==8
    assert r['models']['판매수량'].sum()==8 and r['warehouses']['재고수량'].sum()==12

def test_missing_period_and_stock():
    d=fixture();d['manifest']=d['manifest'].loc[~d['manifest']['자료'].eq('판매현황')];d['stock_totals']=d['stock_totals'].iloc[:1];d['stock']=d['stock'].iloc[:2]
    r=build_flow(d,{'hq_warehouse':'본사'},'가','2026-08-01','2026-08-31')
    assert r['monthly'].loc[r['monthly']['구분'].eq('판매'),'값'].isna().all()
    assert r['missing_snapshot']==1 and r['models'].loc[r['models']['모델'].eq('M2'),'재고수량'].isna().all()

def test_unknown_cost_and_exclusion():
    d=fixture();d['purchase'].loc[d['purchase']['연결품목코드'].eq('B'),'원가검토']=True
    r=build_flow(d,{},'가','2026-08-01','2026-08-31');assert r['unknown_cost_qty']==2 and r['totals']['참고재고금액']==100
    r=build_flow(d,{},'가','2026-08-01','2026-08-31',False);assert r['totals']['매입수량']==114 and r['totals']['판매수량']==78
