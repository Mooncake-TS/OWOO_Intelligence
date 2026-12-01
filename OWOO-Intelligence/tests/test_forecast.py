import unittest
import numpy as np
import pandas as pd
from models.forecast import daily_sales,full_months,seasonal_base,scenario,allocate,business_plan,visitor_plan,choose_model,MODELS
from models.lstm import LSTM

class ForecastTest(unittest.TestCase):
    def setUp(self):
        self.man=pd.DataFrame([{'자료':'판매현황','상태':'읽음','조회시작':pd.Timestamp('2025-01-01'),'조회종료':pd.Timestamp('2025-01-31')}])
        self.s=pd.DataFrame({'거래일':pd.to_datetime(['2025-01-01','2025-01-01','2025-01-02','2025-01-03']), '내부거래':[False,True,False,False], '공급가액':[100.,999.,np.nan,200.], '수량':[2,1,1,4], '창고명':['A','B','A','B'],'대분류':['X','X','Y','Y']})
    def test_coverage_and_internal(self):
        a=daily_sales(self.s,self.man);self.assertEqual(a.iloc[0],100);self.assertTrue(np.isnan(a.iloc[1]));self.assertEqual(a.iloc[3],0);self.assertTrue(full_months(a).isna().all())
        self.assertTrue(daily_sales(self.s,self.man,True).empty)
    def test_partial_switch(self):
        s=pd.concat([self.s,pd.DataFrame([{'거래일':pd.Timestamp('2025-01-02'),'내부거래':False,'공급가액':30}])],ignore_index=True)
        self.assertEqual(daily_sales(s,self.man,False,True).iloc[1],30);self.assertTrue(np.isnan(daily_sales(s,self.man,False,False).iloc[1]))
    def test_lstm_gradient(self):
        rng=np.random.default_rng(1);x=rng.normal(size=(3,4,2));y=rng.normal(size=3);m=LSTM(2,3);g=m.gradients(x,y)
        for key,ix in [('W',(1,2)),('b',(2,)),('V',(1,0)),('a',(0,))]:
            p=m.params[key];old=p[ix];h=1e-5;p[ix]=old+h;hi=np.mean((m.predict(x)-y)**2);p[ix]=old-h;lo=np.mean((m.predict(x)-y)**2);p[ix]=old;self.assertAlmostEqual(g[key][ix],(hi-lo)/(2*h),places=5)
    def test_scenario_preserves_actual(self):
        p=pd.DataFrame({'월':['2027-01','2027-02','2027-03'],'실적':[100.,np.nan,np.nan],'기준전망':[100.,100.,np.nan]});z=scenario(p,10,10,1,0,1,0,5);self.assertEqual(z['기준'][0],100);self.assertAlmostEqual(z['기준'][1],122.1);self.assertTrue(np.isnan(z['기준'][2]))
    def test_fallback(self):
        m=pd.Period('2027-01');h=pd.Series({m-24:100,m-12:np.nan});self.assertEqual(seasonal_base(h,m),(100.,'2025-01'))
    def test_allocation(self):
        p=pd.DataFrame({'월':['2027-01'],'실적':[np.nan],'참조월':['2025-01'],'기준':[900.]});z=allocate(p,self.s,'창고명');self.assertAlmostEqual(z['매출'].sum(),900);self.assertAlmostEqual(z['판매수량'].sum(),18)
    def test_selection_common_months(self):
        bt=pd.DataFrame({MODELS[0]:[10,10,10],MODELS[1]:[15,15,15],MODELS[2]:[10,np.nan,np.nan],'실제':[10,10,10]});chosen,score=choose_model(bt);self.assertEqual(chosen,MODELS[0]);self.assertEqual(len(score),2)
    def test_business_cutoff(self):
        idx=pd.date_range('2025-01-01','2026-05-31');a=pd.Series(np.ones(len(idx))*100,index=idx);p,_,_,meta,_=business_plan(a,2026,'2026-03-31');self.assertEqual(meta['학습기준일'],'2026-03-31');self.assertEqual(p['실적'].notna().sum(),3);self.assertTrue(p.loc[p['월'].eq('2026-05'),'실적'].isna().all())
    def test_visitor_missing_or_duplicate(self):
        v=pd.DataFrame({'월':pd.to_datetime(['2025-01-01','2025-02-01','2025-02-01']),'시설명':['F']*3,'입장객수':[10,20,30]});s=self.s.drop(index=2);z=visitor_plan(v,s,self.man,'F',['A','B'],2026,10,10);self.assertAlmostEqual(z.loc[0,'매출 전망'],363);self.assertTrue(np.isnan(z.loc[1,'매출 전망']))

if __name__=='__main__':unittest.main()
