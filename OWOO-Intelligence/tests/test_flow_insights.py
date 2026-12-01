import numpy as np
import pandas as pd
from core.flow_insights import display_name, names_for_models, profit_estimates, seasonal_projection


def test_display_names_preserve_distinct_models():
    sku=pd.DataFrame({'모델':['A','A','B'],'상품명':['영우 스킨슈즈 [145]','영우 스킨슈즈 [155]','영우 스킨슈즈']},index=['a','b','c'])
    master=pd.DataFrame({'SIZE':['145','155','145']},index=sku.index)
    result=names_for_models(sku,master)
    assert result['A']=='영우 스킨슈즈 (A)' and result['B']=='영우 스킨슈즈 (B)'
    assert display_name('영우 스킨슈즈 [145]','145')=='영우 스킨슈즈'
    assert display_name('상품 [2026]','145')=='상품 [2026]'


def test_profit_different_sku_prices_and_unpriced():
    sales=pd.DataFrame({'연결품목코드':['A','B','C'],'수량':[1,10,4],'공급가액':[100,200,40]})
    stock=pd.DataFrame({'품목코드':['A','B','C'],'재고수량':[5,2,9],'참고단가':[40,5,np.nan]})
    p=profit_estimates(sales,stock,pd.Series({'A':40,'B':5}),pd.Series({'A':100,'B':20}),True)
    assert p['추정판매원가']==90 and p['추정실현이익']==210
    assert p['재고예상매출']==540 and p['재고예상이익']==330
    assert p['재고예상적용수량']==7 and p['재고예상대상수량']==16


def test_seasonal_projection_preserves_unsellable_sku():
    stock=pd.DataFrame({'품목코드':['A','B','C'],'재고수량':[20,30,-5]})
    sales=pd.DataFrame({'연결품목코드':['A','A','B'],'수량':[20,10,900],'거래일':pd.to_datetime(['2025-07-10','2026-07-10','2026-09-10']),'내부거래':[False]*3})
    manifest=pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':['2025-01-01'],'조회종료':['2026-08-31']})
    result=seasonal_projection(sales,stock,manifest,set(),pd.Timestamp('2026-08-31'),{'A','B','C'})
    assert result['positive']==50 and result['negative']==5 and result['no_demand']==30
    assert result['months100'] is None and result['remaining']==30
    assert result['curve']['예상잔량'].is_monotonic_decreasing
    assert result['curve'].iloc[1]['월']=='2026-09'


def test_missing_month_and_midmonth_no_fake_zero():
    stock=pd.DataFrame({'품목코드':['A'],'재고수량':[100]})
    s=pd.DataFrame({'연결품목코드':['A'],'수량':[10],'거래일':pd.to_datetime(['2026-01-10']),'내부거래':[False]})
    m=pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':['2026-01-01'],'조회종료':['2026-02-28']})
    r=seasonal_projection(s,stock,m,set(),pd.Timestamp('2026-03-15'),{'A'})
    assert r['unknown']==100 and r['remaining']==100 and r['months100'] is None
    assert r['curve']['월'].is_unique and r['curve'].iloc[1]['월']=='2026-04'
