import ast
from pathlib import Path
import pandas as pd
from core.executive_diagnosis_v26 import store_diagnostics, visitor_effect, delta_chart

def fixture():
    dates=pd.to_datetime(['2025-01-15','2026-01-15']);
    def f(names,qty,**kw):return pd.DataFrame({'거래일':dates,'창고명':names,'수량':qty,**kw})
    x={'sales':f(['매장','매장'],[100,60]),'proxy_sales':pd.DataFrame({'거래일':[dates[1]],'창고명':['웰리힐리'],'수량':[8]}),'adjustment':pd.DataFrame({'거래일':[dates[1]],'창고명':['웰리힐리'],'수량':[-8]}),'transfer':pd.DataFrame({'거래일':dates,'출고창고명':['HQ','HQ'],'입고창고명':['매장','매장'],'수량':[110,90]}),'stock':pd.DataFrame({'기준일':pd.to_datetime(['2025-01-01','2026-01-01','2026-01-31']),'창고명':['매장']*3,'재고수량':[10,20,50]})}
    d={'manifest':pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp(y,1,1),'조회종료':pd.Timestamp(y,1,31)} for y in (2025,2026) for k in ('판매현황','창고이동','재고조정') if not(y==2025 and k=='재고조정')]),'blocked':set(),'stock':x['stock'],'visitors':pd.DataFrame({'시설명':['매장','매장'],'월':pd.to_datetime(['2025-01-01','2026-01-01']),'입장객수':[1000,800]})}
    return d,x,{'hq_warehouse':'HQ'}

def test_diagnosis_comparison_and_missing():
    d,x,cfg=fixture();r=store_diagnostics(d,x,cfg,2026,(1,1)).set_index('매장')
    assert r.loc['매장','ERP 판매 증감']==-40 and r.loc['매장','금년 판매가능 참고']==110
    assert pd.isna(r.loc['매장','전년 기말재고'])
    assert r.loc['웰리힐리','금년 판매']==8 and pd.isna(r.loc['웰리힐리','전년 판매'])
    assert pd.isna(r.loc['웰리힐리','판매 증감'])
    v=visitor_effect(d,x,cfg,'매장',2026,(1,1),['매장','웰리힐리'])
    assert v['months']==1 and v['pv']==1000 and v['cv']==800
    assert abs(v['traffic']+v['efficiency']+40)<1e-8
    assert visitor_effect(d,x,cfg,'웰리힐리',2026,(1,1),['매장','웰리힐리']) is None
    assert len(delta_chart(r.reset_index(),'매장','ERP 판매 증감','개').data)==1

def test_v26_route():
    root=Path(__file__).resolve().parents[1];theme=ast.parse((root/'theme_screen.py').read_text())
    assert any(isinstance(n,ast.ImportFrom) and n.module=='core.executive_view_v26' for n in ast.walk(theme))
    view=(root/'core/executive_view_v26.py').read_text();assert 'render_diagnosis(st,d,x,m,cfg,year,(1,b))' in view and 'render_sales_comparisons' not in view
    assert 'TEST v2.6' in (root/'app.py').read_text()

def test_store_adjustment_reconciliation():
    d,x,cfg=fixture()
    d['manifest']=pd.concat([d['manifest'],pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp(2026,1,1),'조회종료':pd.Timestamp(2026,1,31)} for k in ('자가사용','폐기현황')])],ignore_index=True)
    x['adjustment']=pd.concat([x['adjustment'],pd.DataFrame({'거래일':[pd.Timestamp('2026-01-20')],'창고명':['매장'],'수량':[-5]})],ignore_index=True)
    x['self_use']=pd.DataFrame({'거래일':[pd.Timestamp('2026-01-20')],'창고명':['매장'],'수량':[2]})
    x['disposal']=pd.DataFrame({'거래일':[pd.Timestamp('2026-01-20')],'수량':[3]})
    r=store_diagnostics(d,x,cfg,2026,(1,1)).set_index('매장').loc['매장']
    assert r['금년 기타 재고조정']==-5
    assert r['금년 창고확인 폐기']==0
    assert r['금년 계산재고']==43
    assert r['금년 재고차이']==7

def test_v262_layout_and_six_kpis():
    root=Path(__file__).resolve().parents[1]
    view=ast.parse((root/'core/executive_view_v26.py').read_text())
    diag=ast.parse((root/'core/executive_diagnosis_v26.py').read_text())
    def headers(tree):
        return [n.args[0].value for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='subheader' and n.args and isinstance(n.args[0],ast.Constant)]
    assert [h[:2] for h in headers(view)+headers(diag)]==['1.','2.','3.','4.','5.']
    for tree in (view,diag):
        assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='caption' for n in ast.walk(tree))
    kpi=next(n for n in diag.body if isinstance(n,ast.FunctionDef) and n.name=='render_kpis')
    assert sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='metric' for n in ast.walk(kpi))==6
    assert 'TEST v2.6.4' in (root/'app.py').read_text()

def test_v262_hq_and_raw_gap():
    d,x,cfg=fixture()
    extra=[{'자료':k,'상태':'읽음','조회시작':pd.Timestamp(2026,1,1),'조회종료':pd.Timestamp(2026,1,31)} for k in ('매입현황','자가사용','폐기현황')]
    d['manifest']=pd.concat([d['manifest'],pd.DataFrame(extra)],ignore_index=True)
    x['purchase']=pd.DataFrame({'거래일':[pd.Timestamp('2026-01-10')],'수량':[100]})
    x['self_use']=pd.DataFrame(columns=['거래일','창고명','수량'])
    x['disposal']=pd.DataFrame(columns=['거래일','수량'])
    # Existing 20 + 90 - 60 = 50 matches the store's recorded closing stock.
    r=store_diagnostics(d,x,cfg,2026,(1,1)).set_index('매장')
    assert r.loc['매장','금년 단순 재고차이']==0
    assert r.loc['매장','금년 재고차이']==0
    assert r.loc['HQ','금년 매입']==100
    assert r.loc['HQ','금년 계산재고']==10
    assert r.loc['HQ','금년 재고차이']==-10


def test_v264_waterfall_and_order():
    from core.executive_diagnosis_v26 import visitor_waterfall
    for v in ({'pq':9167,'cq':5189,'traffic':-699.23,'efficiency':-3278.77}, {'pq':100,'cq':120,'traffic':-10,'efficiency':30}, {'pq':100,'cq':75,'traffic':20,'efficiency':-45}):
        fig=visitor_waterfall(v,2026)
        assert len(fig.data)==4 and len(fig.layout.shapes)==3
        assert fig.data[0].base[0]==0 and fig.data[3].base[0]==0
        assert fig.data[0].y[0]==v['pq'] and fig.data[3].y[0]==v['cq']
        assert abs(fig.data[1].y[0]-abs(v['traffic']))<1e-8
        assert abs(fig.data[2].y[0]-abs(v['efficiency']))<1e-8
        assert list(fig.layout.xaxis.ticktext)[1:3]==['입장객<br>변화분','고객당 판매<br>변화분']
    data=pd.DataFrame({'항목':['입장객 변화분','고객당 판매 변화분'],'증감':[-699,-3279]})
    assert list(delta_chart(data,'항목','증감','개',sort=False).data[0].y)==data['항목'].tolist()
