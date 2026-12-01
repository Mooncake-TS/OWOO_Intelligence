import unittest
import pandas as pd
import numpy as np
from core.supplier_inventory import summary,monthly_qty,item_detail,fifo,cohort_table,qty

class SupplierInventoryTests(unittest.TestCase):
    def fixture(self):
        a,b=pd.Timestamp('2026-01-01'),pd.Timestamp('2026-08-31')
        dates=pd.to_datetime(['2026-01-02','2026-01-03','2026-01-04','2026-01-05'])
        m=pd.DataFrame({'품목코드':['A','B','C'],'품목명':['A','B','Candy'],'모델번호':['A','B','C'],'COLOR':['BLK']*3,'SIZE':['M']*3,'대분류':['기타']*3,'소분류':['기타','기타','사탕']})
        p=pd.DataFrame({'거래일':dates,'연결품목코드':['A','B','B','C'],'수량':[100.,20.,30.,300.],'거래처통합명':['X','X','Y','X'],'대분류':['기타']*4,'소분류':['기타','기타','기타','사탕']})
        s=pd.DataFrame({'거래일':pd.to_datetime(['2026-01-10','2026-02-10','2026-03-01','2026-01-10','2026-01-10']),'연결품목코드':['A','A','B','C','A'],'수량':[50.,30.,20.,200.,10.],'내부거래':[False,False,False,False,True],'대분류':['기타']*5,'소분류':['기타','기타','기타','사탕','기타']})
        stock=pd.DataFrame({'기준일':[a,a,b,b],'품목코드':['A','B','A','B'],'재고수량':[20.,0.,30.,30.]})
        man=pd.DataFrame({'자료':['매입현황','판매현황','창고이동','자가사용','폐기현황'],'상태':['읽음']*5,'조회시작':[a]*5,'조회종료':[b]*5})
        return dict(master=m,purchase=p,sales=s,stock=stock,stock_totals=stock.rename(columns={'재고수량':'합계'}),manifest=man,blocked=set(),transfer=pd.DataFrame(),self_use=pd.DataFrame(),disposal=pd.DataFrame()),a,b
    def test_summary_no_double_count(self):
        d,a,b=self.fixture();p,s,sets,t=summary(d,a,b);self.assertEqual(qty(p),150);self.assertEqual(qty(s),100);self.assertEqual(t['관련 순판매 (중복 제거)'].sum(),100);self.assertEqual(t.loc[t['거래처'].eq('복수 조달처 (공통)'),'관련 순판매 (중복 제거)'].iloc[0],20);self.assertTrue(t.loc[t['거래처'].eq('X'),'판매/매입(%)'].isna().all());x,y,z=item_detail(d,p,s,sets,'X');self.assertEqual(len(z),2);self.assertEqual(qty(y),100)
    def test_fifo_opening_internal_and_maturity(self):
        d,a,b=self.fixture();lots,meta=fifo(d,a,b);row=lots.loc[lots['품목코드'].eq('A')].iloc[0];self.assertEqual(row['정상판매량'],70);self.assertEqual(row['기타반출량'],0);self.assertEqual(row['추정잔량'],30);self.assertEqual(row['30일판매량'],40);self.assertEqual(row['60일판매량'],70);self.assertFalse(cohort_table(lots).empty);self.assertTrue(np.allclose(lots['매입수량'],lots['정상판매량']+lots['기타반출량']+lots['추정잔량']))
    def test_fifo_snapshot_mismatch(self):
        d,a,b=self.fixture();d['stock_totals'].loc[2,'합계']=29;lots,meta=fifo(d,a,b);self.assertFalse(lots['품목코드'].eq('A').any())
    def test_fifo_coverage_gap(self):
        d,a,b=self.fixture();d['manifest'].loc[1,'조회종료']=a;lots,meta=fifo(d,a,b);self.assertTrue(lots.empty)
    def test_monthly_gap(self):
        d,a,b=self.fixture();d['manifest'].loc[1,'조회종료']=pd.Timestamp('2026-02-28');p,s,_,_=summary(d,a,b);q=monthly_qty(d,p,s,a,b);self.assertTrue(q.loc[q['구분'].eq('판매')&q['월'].eq('2026-03'),'수량'].isna().all())
