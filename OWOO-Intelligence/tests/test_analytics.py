import unittest
import pandas as pd
from core.analytics import coverage,monthly,supplier_codes,stock_check
class AnalyticsTests(unittest.TestCase):
    def test_partial_month(self):
        man=pd.DataFrame({'자료':['판매현황','판매현황'],'상태':['읽음','읽음'],'조회시작':['2025-01-01','2025-02-28'],'조회종료':['2025-01-31','2025-02-28']})
        x=pd.DataFrame({'거래일':pd.to_datetime(['2025-01-01','2025-02-28']),'공급가액':[10,20]})
        q=monthly(x,man,'판매현황','2025-01-01','2025-03-31')
        self.assertEqual(q['금액'].iloc[0],10); self.assertTrue(q['금액'].iloc[1:].isna().all()); self.assertEqual(q['관측금액'].iloc[1],20)
    def test_shared_not_exclusive(self):
        p=pd.DataFrame({'연결품목코드':['a','a','b'],'거래처통합명':['X','Y','X'],'수량':[1,1,1]})
        self.assertEqual(supplier_codes(p,'X'),({'b'},{'a'}));self.assertEqual(supplier_codes(p,'Y'),(set(),{'a'}))
    def test_stock_check(self):
        t=pd.Timestamp('2025-01-01');d={'stock_totals':pd.DataFrame({'기준일':[t],'합계':[5]}),'stock':pd.DataFrame({'기준일':[t,t],'재고수량':[7,-2]})};self.assertEqual(stock_check(d)['차이'].iloc[0],0)
if __name__=='__main__':unittest.main()
