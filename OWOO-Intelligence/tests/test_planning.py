import unittest
import pandas as pd
from core.planning import planning,purchase_review

class PlanningTests(unittest.TestCase):
    def fixture(self):
        day=pd.Timestamp('2026-08-31');a=day-pd.Timedelta(days=29)
        stock=pd.DataFrame({'기준일':[day]*4,'품목코드':['A','A','A','B'],'창고명':['HQ','X','Y','X'],'재고수량':[100.,0.,0.,-1.]})
        tot=pd.DataFrame({'기준일':[day]*2,'품목코드':['A','B'],'합계':[100.,-1.]})
        sales=pd.DataFrame({'거래일':[day]*5,'연결품목코드':['A','A','A','B','C'],'창고명':['X','Y','HQ','X','X'],'내부거래':[False,False,True,False,False],'수량':[300.,300.,999.,30.,30.]})
        m=pd.DataFrame({'품목코드':['A','B','C'],'품목명':['A','B','C'],'바코드':['a','b','c']})
        manifest=pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':[a],'조회종료':[day]})
        return dict(stock=stock,stock_totals=tot,sales=sales,purchase=pd.DataFrame(),master=m,manifest=manifest,blocked=set()),day
    def test_allocation_no_double(self):
        d,day=self.fixture();z,r,m,i=planning(d,day,['HQ','X','Y'],lead=3,safety=2,review=5)
        row=z.set_index('품목코드').loc['A'];self.assertEqual(row['재배치량'],100);self.assertEqual(row['조달검토량'],100);self.assertEqual(m['이동검토량'].sum(),100);self.assertEqual(row['관측순판매'],600)
    def test_missing_and_negative(self):
        d,day=self.fixture();z,*_=planning(d,day,['HQ','X','Y']);z=z.set_index('품목코드');self.assertFalse(z.loc['B','평가가능']);self.assertTrue(pd.isna(z.loc['C','조달검토량']))
    def test_gap(self):
        d,day=self.fixture();d['manifest'].loc[0,'조회종료']=day-pd.Timedelta(days=1);z,r,m,i=planning(d,day,['HQ','X','Y']);self.assertFalse(i['complete']);self.assertTrue(z['조달검토량'].isna().all());self.assertTrue(m.empty)
    def test_donor_scope(self):
        d,day=self.fixture();z,r,m,i=planning(d,day,['X','Y'],lead=3,safety=2,review=5);self.assertTrue(m.empty);self.assertEqual(z.set_index('품목코드').loc['A','조달검토량'],200)
    def test_total_discrepancy(self):
        d,day=self.fixture();d['stock_totals'].loc[0,'합계']=101;z,r,m,i=planning(d,day,['HQ','X','Y']);self.assertFalse(z.set_index('품목코드').loc['A','평가가능']);self.assertTrue(m.empty)
    def test_seasonal_coverage(self):
        d,day=self.fixture();z,r,m,i=planning(d,day,['HQ','X','Y'],method='전년 동일 예정기간');self.assertEqual(i['start'],pd.Timestamp('2025-09-01'));self.assertFalse(i['complete'])
    def test_review(self):
        from test_inventory_analytics import InventoryTests
        d,a,b=InventoryTests().fixture();z,ok,_=purchase_review(d,a,b);self.assertTrue(ok);self.assertEqual(z.iloc[0]['평가'],'추가 검토');d['stock_totals'].loc[1,'합계']=249;z,_,_=purchase_review(d,a,b);self.assertEqual(z.iloc[0]['평가'],'판단 유보')
