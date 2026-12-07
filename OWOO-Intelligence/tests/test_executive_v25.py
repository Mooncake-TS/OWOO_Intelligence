import pandas as pd
from core.executive_flow_charts import store_sales_amounts,combined_monthly_sales,comparison_bars

def test_v25_combined_monthly_and_amounts():
    d={'manifest':pd.DataFrame([{'자료':k,'상태':'읽음','조회시작':pd.Timestamp(f'{y}-01-01'),'조회종료':pd.Timestamp(f'{y}-04-30')} for y,k in [(2025,'판매현황'),(2026,'판매현황'),(2026,'재고조정')]]),'blocked':set()}
    x={'sales':pd.DataFrame({'거래일':pd.to_datetime(['2025-04-10','2026-04-10','2025-04-10']),'창고명':['매장','매장','이전매장'],'수량':[8,10,2],'ERP금액':[80,110,20]}),'proxy_sales':pd.DataFrame({'거래일':pd.to_datetime(['2026-04-10']),'창고명':['웰리힐리'],'수량':[4]})}
    z=combined_monthly_sales(d,x,2026,(1,4));apr=z.iloc[-1]
    assert apr['전년']==10 and apr['금년']==14 and apr['증감']==4
    assert len(comparison_bars(z,2026).data)==2
    a,states=store_sales_amounts(d,x,2026,(1,4));v=a.set_index('항목')
    assert all(states.values()) and v.loc['매장','증감']==30 and v.loc['이전매장','증감']==-20 and '웰리힐리' not in v.index
    f=comparison_bars(a,2026,True); assert len(f.data)==2 and any('+30원' in n.text for n in f.layout.annotations)
