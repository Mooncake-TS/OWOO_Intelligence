import pandas as pd
import numpy as np
from core.sales_policy import gross_sales,apply_sales_policy,display_sales


def fixture():
    base='MAPAA001ZZZ000';special='MAPAA100ZZZ000';jang='MAPAA1100ZZZ000';hair='MAPAA00BLK000';pack='MAPAA1000BLK000';normal='NORMAL'
    m=pd.DataFrame({'품목코드':[base,special,jang,hair,pack,normal],'품목명':['샴푸','김해샴푸','장암샴푸','머리끈','장암 세트','수영복'],'소분류':['자판기']*5+['남성인'],'대분류':['기타용품']*5+['수영복'],'출고단가':[1000,1500,500,1000,1000,22000],'모델번호':['a','b','c','d','e','f']})
    date=pd.Timestamp('2026-11-30')
    s=pd.DataFrame({'거래일':[date]*4,'창고명':['김해롯데']*4,'품목명':['일반','샴푸','자판기 매출','누락'],'연결품목코드':[normal,base,'',normal],'소분류':['남성인','자판기','','남성인'],'수량':[2,100,np.nan,1],'공급가액':[20000,99999,50000,10000],'부가세':[2000,10000,5000,np.nan],'합계':[22000,109999,55000,np.nan],'내부거래':[False]*4})
    t=pd.DataFrame({'거래일':[date]*7+[date+pd.Timedelta(days=1)],'출고창고명':['본사','본사','김해롯데','본사','본사','김해롯데','본사','본사'],'입고창고명':['김해롯데','김해롯데','본사','장암 아일랜드캐슬','장암 아일랜드캐슬','장암 아일랜드캐슬','철수점','김해롯데'],'연결품목코드':[base,special,base,base,hair,base,base,base],'수량':[100,50,10,30,4,5,100,500]})
    return {'master':m,'sales':s,'purchase':pd.DataFrame({'수량':[1],'연결품목코드':[base]}),'transfer':t,'stock':pd.DataFrame({'창고명':['본사','김해롯데','장암 아일랜드캐슬']}),'blocked':set(),'manifest':pd.DataFrame({'자료':['판매현황','창고이동'],'상태':['읽음']*2,'조회시작':[date]*2,'조회종료':[date]*2})},base

def test_gross_exact_and_no_invented_tax():
    s=pd.DataFrame({'합계':[111, np.nan,np.nan,0], '공급가액':[100,100,100,100], '부가세':[10,10,np.nan,10]})
    g=gross_sales(s);assert g.iloc[0]==111 and g.iloc[1]==110 and pd.isna(g.iloc[2]) and g.iloc[3]==0

def test_vending_proxy_signed_dest_prices_and_duplicate_prevention():
    d,base=fixture()
    # Other stores sell the same tags normally through ERP; preserve exact amount, SKU, and quantity.
    others=d['sales'].iloc[[1,1,2]].copy();others['창고명']=['장암 아일랜드캐슬','아산스파비스','김해롯데(별도창고)'];others['연결품목코드']=['MAPAA1100ZZZ000',base,''];others['합계']=[15000,22000,33000]
    d['sales']=pd.concat([d['sales'],others],ignore_index=True)
    issues=[];out=apply_sales_policy(d,{'hq_warehouse':'본사'},issues);p=out['vending_sales'];assert len(p)==3
    assert p['수량'].sum()==140
    assert p['판매표시금액'].sum()==210000
    assert p['연결품목코드'].eq(base).all() and p['창고명'].eq('김해롯데').all()
    assert out['vending_status']['suppressed']==2 and out['vending_status']['unknown']==0
    assert out['vending_status']['outside']==0 and out['vending_status']['coverage']
    assert len(out['erp_sales'])==7 and len(out['sales'])==8
    assert out['sales']['판매표시금액'].sum()==302000
    pd.testing.assert_frame_equal(out['sales'].loc[out['sales']['창고명'].isin(others['창고명']),others.columns].reset_index(drop=True),others.reset_index(drop=True),check_dtype=False)
    assert out['sales'].iloc[0]['공급가액']==20000 and display_sales(out['sales']).iloc[0]['공급가액']==22000
    assert out['sales'].iloc[0]['공급가액']==20000


def test_kimhae_unmapped_sku_no_other_store_price():
    d,_=fixture();t=d['transfer'].iloc[[4]].copy();t['입고창고명']='김해 롯데워터파크';d['transfer']=t
    out=apply_sales_policy(d,{'hq_warehouse':'본사'},[]);p=out['vending_sales']
    assert len(p)==1 and pd.isna(p.iloc[0]['판매표시금액']) and out['vending_status']['unknown']==1

def test_vending_missing_transfer_is_flagged():
    d,_=fixture();d['blocked']={'transfer'};out=apply_sales_policy(d,{'hq_warehouse':'본사'},[]);assert not out['vending_status']['coverage'];assert out['vending_status']['rows']==0


def test_four_reports_vat_basis_and_net_profit():
    from test_supplier_flow import fixture as flow_fixture
    from test_swimwear import fixture as swim_fixture
    from test_store_performance import data as store_fixture
    from test_purchase_adequacy import fixture as purchase_fixture
    from core.supplier_flow import build_flow
    from core.swimwear import build_swimwear
    from core.store_performance import build_store_performance
    from core.purchase_adequacy import review
    d=flow_fixture();d['sales']['판매표시금액']=d['sales']['공급가액']*1.1
    r=build_flow(d,{'hq_warehouse':'본사'},'가','2026-08-01','2026-08-31')
    assert np.isclose(r['totals']['판매금액'],198) and np.isclose(r['stores']['공급가액'].sum(),198)
    assert np.isclose(r['profit']['이익산정매출'],180) and r['totals']['매입금액']==180
    d,c=swim_fixture();d['sales']['판매표시금액']=d['sales']['공급가액']*1.1
    r=build_swimwear(d,c,'2026-01-01','2026-01-31');assert np.isclose(r['total']['공급가액'],266200)
    assert np.isclose(r['stores']['공급가액'].sum(),266200)
    d,c=store_fixture();d['sales']['판매표시금액']=d['sales']['공급가액']*1.1
    r=build_store_performance(d,c,'2026-01-01','2026-01-31');assert np.isclose(r['total']['공급가액'],268400)
    assert np.isclose(r['categories']['공급가액'].sum(),268400) and np.isclose(r['monthly']['매출'].sum(),268400)
    d=purchase_fixture();d['sales']['판매표시금액']=d['sales']['공급가액']*1.1
    r=review(d,{},'2026-01-01','2026-01-31',1);z=r['categories'].set_index('대분류');assert np.isclose(z.loc['스킨슈즈','판매금액'],330) and z.loc['스킨슈즈','매입금액']==320
