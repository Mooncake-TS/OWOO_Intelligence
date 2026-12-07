from pathlib import Path
import pandas as pd
from core.executive_monthly_v263 import monthly, declining


def fixture():
    def f(rows):return pd.DataFrame(rows,columns=['거래일','창고명','연결품목코드','수량']).assign(거래일=lambda z:pd.to_datetime(z['거래일']))
    x={'sales':f([('2025-01-01','김해','A',100),('2025-02-01','김해','B',50),('2026-01-01','김해','A',60),('2026-02-01','김해','B',70),('2026-01-01','다른 매장','A',5)]),'proxy_sales':f([('2026-02-01','웰리힐리','A',10)])}
    d={'manifest':pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp(y,1,1),'조회종료':pd.Timestamp(y,2,28)} for y,k in [(2025,'판매현황'),(2026,'판매현황'),(2026,'재고조정')]]),'blocked':set()}
    m=pd.DataFrame({'품목코드':['A','B'],'품목명':['A 모자','B 모자']})
    return d,x,m


def test_monthly_scope_and_decrease():
    d,x,m=fixture()
    a=monthly(d,x,2026,(1,2),'김해');assert a['금년'].tolist()==[60,70];assert a['증감'].tolist()==[-40,20]
    r=declining(d,x,m,2026,(1,2),'김해');assert r['품목코드'].tolist()==['A'];assert r['증감'].tolist()==[-40]
    a=monthly(d,x,2026,(1,2),'김해',{'A'});assert a['금년'].tolist()==[60,0];assert a['증감'].sum()==-40
    a=monthly(d,x,2026,(1,2));assert a['금년'].tolist()==[65,80];assert a['증감'].tolist()==[-35,30]
    r=declining(d,x,m,2026,(1,2));assert r['증감'].tolist()==[-25]


def test_special_no_false_zero_or_comparison():
    d,x,m=fixture();a=monthly(d,x,2026,(1,2),'웰리힐리')
    assert pd.isna(a.loc[0,'금년']) and a.loc[1,'금년']==10
    assert a['전년'].isna().all() and a['증감'].isna().all()
    assert declining(d,x,m,2026,(1,2),'웰리힐리').empty


def test_route_and_number():
    root=Path(__file__).resolve().parents[1];s=(root/'core/executive_view_v26.py').read_text()
    assert '다음 6가지 흐름' in s and 'render_monthly(st,d,x,m,year,(1,b))' in s
    assert '6. 월별로 얼마나 줄어들었나?' in (root/'core/executive_monthly_v263.py').read_text()
