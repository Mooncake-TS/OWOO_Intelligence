import unittest
import pandas as pd
from core.inventory_analytics import trailing_start, inventory_health, sellthrough

class InventoryTests(unittest.TestCase):
    def fixture(self):
        a,b=pd.Timestamp('2025-01-01'),pd.Timestamp('2025-02-01')
        m=pd.DataFrame({'자료':['매입현황','판매현황','창고이동','자가사용','폐기현황'],'상태':['읽음']*5,'조회시작':[a]*5,'조회종료':[b]*5})
        p=pd.DataFrame({'거래일':[a+pd.Timedelta(days=1)],'연결품목코드':['A'],'수량':[600.],'공급가액':[3000.],'거래처통합명':['X'],'원가검토':[False],'원가상태':['비교상 특이사항 없음']})
        s=pd.DataFrame({'거래일':[b-pd.Timedelta(days=1),b],'연결품목코드':['A','A'],'수량':[750.,0.],'내부거래':[False,True],'창고명':['HQ','HQ']})
        st=pd.DataFrame({'기준일':[a,b],'품목코드':['A','A'],'창고명':['HQ','HQ'],'재고수량':[400.,250.]})
        return dict(master=pd.DataFrame(),manifest=m,blocked=set(),purchase=p,sales=s,stock=st,stock_totals=st.rename(columns={'재고수량':'합계'}),transfer=pd.DataFrame(),self_use=pd.DataFrame(),disposal=pd.DataFrame()),a,b
    def test_bounds(self):
        d,a,b=self.fixture();r,complete,_=sellthrough(d,a,b);self.assertTrue(complete);self.assertEqual(r.iloc[0]['추정최소판매량'],350);self.assertEqual(r.iloc[0]['추정최대판매량'],600)
    def test_no_bounds_for_gap(self):
        d,a,b=self.fixture();d['manifest'].loc[1,'조회종료']=a;r,complete,_=sellthrough(d,a,b);self.assertFalse(complete);self.assertTrue(r['추정최소판매량'].isna().all())
    def test_no_bounds_for_difference(self):
        d,a,b=self.fixture();d['stock_totals'].loc[1,'합계']=249;r,_,_=sellthrough(d,a,b);self.assertTrue(r['추정최소판매량'].isna().all())
    def test_no_bounds_for_return(self):
        d,a,b=self.fixture();d['sales'].loc[1,'수량']=-1;r,_,_=sellthrough(d,a,b);self.assertTrue(r['추정최소판매량'].isna().all())
    def test_health_and_cost(self):
        d,a,b=self.fixture();r=inventory_health(d,b,30);self.assertEqual(r.iloc[0]['미판매확인일수'],1);self.assertEqual(r.iloc[0]['참고재고원가'],1250)
    def test_no_future_sales(self):
        d,a,b=self.fixture();r=inventory_health(d,a,30);self.assertEqual(r.iloc[0]['미판매확인일수'],1);self.assertTrue(pd.isna(r.iloc[0]['참고재고원가']))
    def test_trailing_gap(self):
        d,a,b=self.fixture();self.assertIsNone(trailing_start(d['manifest'],'판매현황',b+pd.Timedelta(days=1)))
