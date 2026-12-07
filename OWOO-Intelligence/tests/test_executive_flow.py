import pandas as pd
import numpy as np
from core.executive_flow import prices,selected,yearly,comparison,rankings,snapshot

def test_exec_flow_no_double_count_and_missing():
    m=pd.DataFrame([{'품목코드':'A','품목명':'모자','모델번호':'A','소분류':'캡','입고단가':100}]);base={'연결품목코드':'A','거래일':pd.Timestamp('2026-01-10'),'수량':10}
    tx=lambda **kw:pd.DataFrame([base|kw]);d={'master':m,'purchase':tx(합계=1100),'sales':tx(창고명='매장',합계=2500,수량=5),'transfer':tx(출고창고명='HQ',입고창고명='매장',수량=8),'adjustment':tx(창고명='웰리힐리',수량=-2),'disposal':tx(수량=0),'self_use':tx(수량=0),'blocked':set()}
    d['stock']=pd.DataFrame([{'연결품목코드':'A','기준일':pd.Timestamp(day),'창고명':'HQ','재고수량':q} for day,q in [('2026-01-01',20),('2026-01-31',23)]])
    d['manifest']=pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp('2026-01-01'),'조회종료':pd.Timestamp('2026-01-31')} for k in ['매입현황','판매현황','창고이동','재고조정','자가사용','폐기현황']])
    x=selected(d,{'A'},prices(m));y=yearly(d,x,2026,1,'HQ');assert y['판매가능수량']==30 and y['본사→매장']==8 and y['ERP 판매']==5 and y['기말재고']==23;assert abs(y['판매가능원가(참고)']-3300)<1e-6
    c=comparison(d,x,2026,(1,1),'HQ',True);assert c['전년 ERP 판매'].isna().all();assert c.loc[c['매장'].eq('웰리힐리'),'금년 ERP 판매'].isna().all();assert c.loc[c['매장'].eq('매장'),'금년 본사공급'].iloc[0]==8
    r=rankings(d,x,m,2026,(1,1),'HQ');assert r['금년 판매'].iloc[0]==5 and pd.isna(r['판매 증감률(%)'].iloc[0]);assert snapshot(d,x['stock'],pd.Timestamp('2025-01-01')) is None

def test_exec_adjustment_sales_classification_and_purchase_amount():
    m=pd.DataFrame([{'품목코드':'A','품목명':'모자','모델번호':'A','소분류':'캡','입고단가':100}]);base={'연결품목코드':'A','거래일':pd.Timestamp('2026-04-10'),'수량':10}
    tx=lambda **kw:base|kw
    d={'master':m,'purchase':pd.DataFrame([tx(합계=1100),tx(합계=np.nan,공급가액=1000,부가세=100)]),'sales':pd.DataFrame([tx(창고명='매장',합계=2500,수량=5)]),'transfer':pd.DataFrame([tx(출고창고명='HQ',입고창고명='매장',수량=8)]),'adjustment':pd.DataFrame([tx(창고명='웰리힐리',수량=-4),tx(창고명='웰리힐리',수량=2),tx(창고명='소노캄 경주',수량=-3),tx(창고명='매장',수량=-1)]),'disposal':pd.DataFrame([tx(수량=0)]),'self_use':pd.DataFrame([tx(수량=0)]),'blocked':set()}
    d['stock']=pd.DataFrame([{'연결품목코드':'A','기준일':pd.Timestamp(day),'창고명':'HQ','재고수량':q} for day,q in [('2026-01-01',20),('2026-04-30',29)]])
    d['manifest']=pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp('2026-01-01'),'조회종료':pd.Timestamp('2026-05-31')} for k in ['매입현황','판매현황','창고이동','재고조정','자가사용','폐기현황']])
    x=selected(d,{'A'},prices(m));y=yearly(d,x,2026,4,'HQ');assert y['매입']==20 and y['실제 매입액']==1100;assert y['조정판매']==7 and y['판매(조정포함)']==12 and y['조정(판매제외)']==1;assert y['조정']==y['조정(판매제외)']-y['조정판매'];assert y['기초재고']+y['매입']-y['판매(조정포함)']+y['조정(판매제외)']==29
    c=comparison(d,x,2026,(4,5),'HQ',True);w=c[c['매장'].eq('웰리힐리')];assert w.loc[w['월'].eq(4),'금년 판매(조정포함)'].iloc[0]==4 and w.loc[w['월'].eq(5),'금년 판매(조정포함)'].isna().all();assert w['전년 판매(조정포함)'].isna().all();assert not any('반품' in k for k in c.columns)
    r=rankings(d,x,m,2026,(1,4),'HQ');assert r['금년 판매(조정포함)'].iloc[0]==12 and pd.isna(r['전년 판매(조정포함)'].iloc[0])
