import unittest
from pathlib import Path
import pandas as pd
from core.loader import parse_table
from core.theme_adapter import adapt_frame

class SharedThemeTests(unittest.TestCase):
    def test_adjustment_short_date_signed_quantity(self):
        rows=[['회사 / 2026/01/01 ~ 2026/12/07'],['일자-No.','품목코드','품목명[규격]','창고명','조정수량'],['26/01/28-8','A','모자','본사','-3'],['26/04/02-3','A','모자','매장','2']]
        x,_=parse_table(rows,'adjustment',Path('26년 재고조정.xlsx'),'test',[])
        self.assertEqual(x['수량'].tolist(),[-3,2]);self.assertEqual(x['거래일'].iloc[0],pd.Timestamp('2026-01-28'))
    def test_theme_uses_master_and_warehouse(self):
        x=pd.DataFrame({'연결품목코드':['A'],'대분류':['모자'],'소분류':['야구모자'],'거래일':[pd.Timestamp('2026-01-01')],'창고명':['김해롯데'],'거래처명':[''],'품목명':['야구모자'],'수량':[2],'합계':[20000]})
        z=adapt_frame(x,True);self.assertEqual(z['유형'].iloc[0],'모자');self.assertEqual(z['거래처명'].iloc[0],'김해롯데');self.assertEqual(z['표준SKU'].iloc[0],'A')
