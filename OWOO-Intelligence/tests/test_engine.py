import unittest
from pathlib import Path
import tempfile
import pandas as pd
from core.loader import clean, partnerkey, parse_table, stock_table, filename_period, load, FOLDERS
from core.engine import link, purchase_prices

class EngineTests(unittest.TestCase):
    def test_footer_and_month_subtotal(self):
        rows=[['회사명 / 2025/01/01 ~ 2025/01/31'],['일자-No.','품목코드','품목명(규격)','수량','공급가액','거래처명'],['2025/01/02 -1','0001\t','상품',5,'2,500','영우_총판'],['2025/01 계','','',5,2500,''],['2026/12/01 오후 1:00:00']]
        x,_=parse_table(rows,'purchase',Path('구매현황내역_202501.xlsx'),'test',[])
        self.assertEqual(len(x),1);self.assertEqual(x.iloc[0]['품목코드'],'0001');self.assertEqual(x.iloc[0]['공급가액'],2500)
    def test_duplicate_barcode_no_fanout(self):
        m=pd.DataFrame({'품목코드':['a','b','c'],'바코드':['0001','0001','0002'],'품목명':['옛 이름','새 이름','기타'],'모델번호':['X','X','Y'],'대분류':['수경','수경','수모']})
        s=pd.DataFrame({'바코드':['0001','0001','0002','9999'],'품목명':['새 이름','모름','기타','미등록']})
        x=link(s,m);self.assertEqual(len(x),4);self.assertEqual(x['연결품목코드'].tolist(),['b','','c','']);self.assertEqual(x.iloc[1]['모델번호'],'X')
    def test_explicit_sku_not_overwritten(self):
        m=pd.DataFrame({'품목코드':['a'],'바코드':['1'],'품목명':['상품']})
        x=link(pd.DataFrame({'품목코드':['old'],'바코드':['1']}),m);self.assertEqual(x.iloc[0]['연결품목코드'],'')
    def test_internal_alias(self):
        self.assertEqual(partnerkey(' 영우_총판 '),partnerkey('영우 총판'));self.assertNotEqual(partnerkey('영우 총판 거래처'),partnerkey('영우 총판'))
    def test_weighted_cost(self):
        x=pd.DataFrame({'연결품목코드':['a','a','a'],'거래유형':['외부 직접 매입','내부 조달','내부 조달'],'수량':[10,30,-3],'공급가액':[100,600,-60],'원가검토':[False,True,True]})
        r=purchase_prices(x);self.assertAlmostEqual(r[r['거래유형'].eq('전체 조달')]['참고가중단가'].iloc[0],17.5)
    def test_stock_columns(self):
        x=pd.DataFrame({'품목코드':['001'],'품목명':['상품'],'바코드':['1'],'합계':['5'],'본사':['7'],'매장':['-2'],'출고단가':['9000']})
        r,_,_=stock_table(x,Path('재고현황_20250101.csv'),[]);self.assertEqual(r['재고수량'].sum(),5);self.assertNotIn('출고단가',r['창고명'].tolist())
    def test_overlap_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/FOLDERS['purchase'];p.mkdir()
            for name in ['구매현황내역_202501.csv','매입현황_20250101~20250131.csv']:
                (p/name).write_text('일자-No.,품목코드,수량,공급가액,거래처명\n2025/01/02 -1,001,2,20,A\n',encoding='utf-8-sig')
            d=load(td);self.assertIn('purchase',d['blocked']);self.assertTrue(d['purchase'].empty)
if __name__=='__main__':unittest.main()
