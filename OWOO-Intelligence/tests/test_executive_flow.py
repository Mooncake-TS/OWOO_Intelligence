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
