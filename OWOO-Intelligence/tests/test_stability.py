import unittest,io,tempfile
from pathlib import Path
import pandas as pd
import numpy as np
from openpyxl import load_workbook
from core.presentation import NAVIGATION,export_bytes,safe_export
from core.loader import stock_table,load,parse_table
from core.analytics import monthly

class Stability(unittest.TestCase):
    def test_nav_all_unique(self):
        menus=[m for g in NAVIGATION.values() for m in g]
        self.assertEqual(len(menus),14);self.assertEqual(len(set(menus)),14)
    def test_csv_encoding_and_protection(self):
        x=pd.DataFrame({'품목코드':['001','  =1+1','@cmd','정상'],'수량':[1,2,-3,4]})
        a=export_bytes(x,'csv');self.assertTrue(a.startswith(b'\xef\xbb\xbf'))
        z=pd.read_csv(io.BytesIO(a),dtype={'품목코드':str});self.assertEqual(z['품목코드'].tolist(),['001',"'  =1+1","'@cmd",'정상']);self.assertEqual(z['수량'].tolist(),[1,2,-3,4]);self.assertEqual(x.iloc[1,0],'  =1+1')
    def test_xlsx_values_and_no_formula(self):
        x=pd.DataFrame({'품목코드':['001','=1+1'],'수량':[3,np.nan],'기준일':[pd.Timestamp('2026-08-31'),pd.NaT]})
        wb=load_workbook(io.BytesIO(export_bytes(x,'xlsx')),read_only=True);rows=list(wb.active.iter_rows(max_col=3));self.assertEqual(rows[1][0].value,'001');self.assertEqual(rows[2][0].data_type,'s');self.assertIsNone(rows[2][1].value);self.assertEqual(rows[1][2].value.year,2026);wb.close()
    def test_sparse_matches_old_melt(self):
        frame=pd.DataFrame({'품목코드':['A','B','C'],'품목명':['a','b','c'],'바코드':['1','2','3'],'합계':['0','3','-2'],'본사':['0','3','0'],'매장':['0','0','-2'],'빈창고':['0','0','0'],'출고단가':['1','2','3']})
        x,tot,_=stock_table(frame,Path('재고현황_20260101.csv'),[])
        self.assertEqual(len(x),5);self.assertEqual(x['재고수량'].sum(),1);self.assertEqual(tot['합계'].sum(),1);self.assertEqual(set(x['창고명']),{'본사','매장','빈창고'})
    def test_empty_manifest_schema(self):
        with tempfile.TemporaryDirectory() as d:self.assertIn('조회시작',load(d)['manifest'])
    def test_partial_amount_marked(self):
        man=pd.DataFrame({'자료':['판매현황'],'상태':['읽음'],'조회시작':['2026-01-01'],'조회종료':['2026-01-31']})
        s=pd.DataFrame({'거래일':pd.to_datetime(['2026-01-01','2026-01-02']),'공급가액':[100,np.nan]})
        z=monthly(s,man,'판매현황','2026-01-01','2026-02-28');self.assertEqual(z.iloc[0]['금액'],100);self.assertIn('잠정',z.iloc[0]['상태']);self.assertTrue(pd.isna(z.iloc[1]['금액']))
    def test_date_parsing(self):
        rows=[['일자-No.','품목코드','수량','공급가액','거래처명'],['2025/1/2 -1','A','1','1','B'],['2025-01-02 -2','A','2','2','B'],['2025/02/30 -1','A','1','1','B'],['2025/01/02 오후 1:00']]
        x,_=parse_table(rows,'purchase',Path('test.csv'),'CSV',[]);self.assertEqual(len(x),2);self.assertTrue(x['거래일'].eq(pd.Timestamp('2025-01-02')).all())
    def test_load_progress(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)/'매입현황';d.mkdir();(d/'구매현황내역_202501.csv').write_text('일자-No.,품목코드,수량,공급가액,거래처명\n2025/01/02 -1,001,1,10,A\n',encoding='utf-8-sig')
            events=[];r=load(td,progress=lambda value,label:events.append((value,label)))
            self.assertEqual(len(r['purchase']),1);self.assertTrue(events);self.assertEqual(events[-1][0],.75);self.assertEqual([v for v,_ in events],sorted(v for v,_ in events))
if __name__=='__main__':unittest.main()
