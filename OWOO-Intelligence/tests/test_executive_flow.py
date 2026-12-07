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


def test_exec_flow_balance_and_observed_sales():
    from core.executive_flow import flow_balance,report_sales
    a={'판매가능수량':52990,'판매(조정포함)':42277,'기말재고':10772,'조정(판매제외)':-60,'자가사용':7,'폐기':12,'ERP 판매':40981,'조정판매':1296}
    assert flow_balance(a)==(-59,-138)
    b={'판매가능수량':80454,'판매(조정포함)':40909,'기말재고':37031,'조정(판매제외)':-2627,'자가사용':20,'폐기':91}
    assert flow_balance(b)==(2514,-224)
    day=pd.Timestamp('2026-04-10');x={'sales':pd.DataFrame({'거래일':[day,day],'수량':[5,np.nan]}),'proxy_sales':pd.DataFrame({'거래일':[day],'수량':[2]})}
    v,partial=report_sales({},x,2026,11,{'ERP 판매':np.nan,'조정판매':np.nan})
    assert v['판매(조정포함)']==7 and len(partial)==2
    v,partial=report_sales({'blocked':{'sales','adjustment'}},x,2026,11,{'ERP 판매':np.nan,'조정판매':np.nan})
    assert pd.isna(v['판매(조정포함)'])
    v,partial=report_sales({},x,2026,11,a)
    assert v['판매(조정포함)']==42277 and not partial


def test_v24_warehouse_lanes_and_monthly_comparison():
    from core.executive_flow import warehouse_flow,monthly_sales_chart_data
    from core.executive_flow_charts import warehouse_figure,monthly_figure
    day=pd.Timestamp('2026-04-10');prior=pd.Timestamp('2025-04-10');hq='HQ'
    m=pd.DataFrame([{'품목코드':'A','품목명':'모자','모델번호':'A','소분류':'캡','입고단가':100}]);base={'연결품목코드':'A','거래일':day}
    tx=lambda **kw:base|kw
    d={'master':m,'purchase':pd.DataFrame([tx(수량=20,합계=2200)]),'sales':pd.DataFrame([tx(창고명='인스파이어 스플래쉬베이',수량=5,합계=2500),tx(창고명='인스파이어 스플래시베이',수량=3,합계=1500),tx(창고명='인스파이어 스플래시베이',수량=4,합계=2000,거래일=prior)]),'transfer':pd.DataFrame([tx(출고창고명=hq,입고창고명='인스파이어 스플래시베이',수량=8),tx(출고창고명=hq,입고창고명='웰리힐리',수량=5),tx(출고창고명='인스파이어 스플래시베이',입고창고명='웰리힐리',수량=1)]),'adjustment':pd.DataFrame([tx(창고명='웰리힐리',수량=-4),tx(창고명='웰리힐리',수량=2)]),'disposal':pd.DataFrame([tx(수량=0)]),'self_use':pd.DataFrame([tx(수량=0)]),'blocked':set()}
    d['stock']=pd.DataFrame([{'연결품목코드':'A','기준일':pd.Timestamp(date),'창고명':w,'재고수량':v} for date,w,v in [('2026-01-01',hq,20),('2026-01-01','인스파이어 스플래시베이',4),('2026-01-01','웰리힐리',2),('2026-04-30',hq,27),('2026-04-30','인스파이어 스플래시베이',3),('2026-04-30','웰리힐리',6)]])
    d['manifest']=pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp(f'{y}-01-01'),'조회종료':pd.Timestamp(f'{y}-04-30')} for y in (2025,2026) for k in ['매입현황','판매현황','창고이동','재고조정','자가사용','폐기현황'] if not(y==2025 and k=='재고조정')])
    x=selected(d,{'A'},prices(m));a=yearly(d,x,2026,4,hq);z,meta=warehouse_flow(d,x,2026,4,hq);v=z.set_index('창고')
    assert len(v)==3 and meta['purchase_assumed_hq']
    assert v.loc[hq,'매입']==20 and v.loc['인스파이어 스플래시베이','판매']==8
    assert v.loc['웰리힐리','본사공급']==5 and v.loc['웰리힐리','이동입고']==6 and v.loc['웰리힐리','판매']==4 and v.loc['웰리힐리','기타 재고조정']==2
    assert z['이동입고'].sum()==z['이동출고'].sum()==14 and z['본사공급'].sum()==13
    assert z['기초재고'].sum()==a['기초재고'] and z['판매'].sum()==a['판매(조정포함)'] and z['기말재고'].sum()==a['기말재고']
    mon=monthly_sales_chart_data(d,x,2026,4);apr=mon.iloc[-1];assert apr['ERP 증감률(%)']==100 and apr['금년 조정판매']==4 and pd.isna(apr['전년 조정판매'])
    assert len(monthly_figure(mon,2026).data)==3 and len(warehouse_figure(z,meta,hq,2026,4,a).layout.shapes)>0


def test_v24_missing_and_partial_months():
    from core.executive_flow import monthly_sales_chart_data
    x={'sales':pd.DataFrame({'거래일':[pd.Timestamp('2025-02-04'),pd.Timestamp('2026-02-05')],'수량':[8,10]}),'proxy_sales':pd.DataFrame()}
    d={'manifest':pd.DataFrame([{'자료':'판매현황','상태':'읽음','조회시작':pd.Timestamp('2026-02-01'),'조회종료':pd.Timestamp('2026-02-28')}]),'blocked':set()}
    z=monthly_sales_chart_data(d,x,2026,2);assert pd.isna(z.iloc[0]['전년 ERP']) and pd.isna(z.iloc[0]['금년 ERP'])
    assert z.iloc[1]['전년 ERP']==8 and not z.iloc[1]['전년 ERP 완전'] and z.iloc[1]['금년 ERP']==10 and pd.isna(z.iloc[1]['ERP 증감률(%)'])
