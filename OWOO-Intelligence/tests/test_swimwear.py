import numpy as np
import pandas as pd
from core.swimwear import build_swimwear,store_options,GROUPS


def fixture():
    m=pd.DataFrame([
        ('a','A','수영복','남 성인','남성 수영복 [100]','100'),
        ('b','A','수영복','남 성인','남성 수영복 [110]','110'),
        ('c','C','수영복','여 성인','여성 수영복',''),
        ('d','D','수영복','남 아동','남아 수영복',''),
        ('e','E','수영복','여아','여아 수영복',''),
        ('f','F','수영복','','분류 미정',''),
        ('g','G','기타용품','사탕','사탕','')],columns=['품목코드','모델번호','대분류','소분류','품목명','SIZE'])
    rows=[]
    def add(code,day,wh,q,amt,internal=False,uncertain=False):
        x=m.set_index('품목코드').loc[code];rows.append(dict(거래일=pd.Timestamp(day),창고명=wh,수량=q,공급가액=amt,내부거래=internal,대분류='' if uncertain else x['대분류'],소분류=x['소분류'],모델번호='' if uncertain else x['모델번호'],연결품목코드='' if uncertain else code))
    add('a','2026-01-02','영종도수피',10,100000);add('b','2026-01-03','영종도 수피',5,50000);add('a','2026-01-04','영종도 수피',-1,-10000)
    add('c','2026-01-02','인스파이어 스플래쉬베이',4,60000);add('d','2026-01-02','인스파이어 스플래시베이',2,20000)
    add('e','2026-01-02','영종도 수피',1,12000);add('f','2026-01-02','영종도 수피',2,10000)
    add('g','2026-01-02','영종도 수피',1000,1000);add('a','2026-01-02','본사창고(천안)',99,99000);add('a','2026-01-02','영종도 수피',99,99000,True)
    add('a','2025-01-02','영종도 수피',7,70000);add('a','2026-01-02','영종도 수피',1,1000,uncertain=True)
    manifest=pd.DataFrame([('판매현황','읽음',pd.Timestamp(f'{y}-01-01'),pd.Timestamp(f'{y}-01-31')) for y in (2025,2026)],columns=['자료','상태','조회시작','조회종료'])
    return dict(master=m,sales=pd.DataFrame(rows),manifest=manifest,blocked=set()),{'hq_warehouse':'본사창고(천안)'}


def test_scope_aliases_category_names_and_signed_quantities():
    d,c=fixture();r=build_swimwear(d,c,'2026-01-01','2026-01-31')
    assert r['total']['수량']==23
    assert r['total']['공급가액']==242000
    assert r['prior']['수량']==7
    assert r['categories'].set_index('구분')['수량'].to_dict()==dict(zip(GROUPS,[14,4,2,1,2]))
    assert len(r['stores'])==2 and r['unresolved']==1 and r['excluded_rows']==1
    assert r['products'].query('모델=="A"').iloc[0]['상품']=='남성 수영복'
    assert r['products'].query('모델=="A"').iloc[0]['수량']==14
    assert r['stores']['수량'].sum()==sum(v['total']['수량'] for v in r['detail'].values())==23
    assert r['store_groups']['공급가액'].sum()==r['categories']['공급가액'].sum()==242000
    assert r['monthly']['수량'].sum()==23


def test_missing_period_not_zero():
    d,c=fixture();r=build_swimwear(d,c,'2026-01-01','2026-02-28')
    assert not r['complete']
    assert r['monthly'].loc[r['monthly']['월'].eq('2026-02'),'수량'].isna().all()
    assert r['total']['수량']==23


def test_missing_amount_and_selected_store():
    d,c=fixture();d['sales'].loc[0,'공급가액']=np.nan
    r=build_swimwear(d,c,'2026-01-01','2026-01-31',['영종도 수피'])
    assert r['missing']['공급가액']==1 and r['total']['수량']==17
    assert r['detail']['영종도 수피']['missing']['공급가액']==1
    assert r['categories'].query('구분=="여성 성인"').iloc[0]['수량']==0


def test_alias_excluded_consistently_and_no_rows():
    d,c=fixture();c['excluded_warehouses']=['영종도수피'];assert store_options(d,c)==['인스파이어 스플래시베이']
    r=build_swimwear(d,c,'2026-01-20','2026-01-31');assert r['total']['수량']==0 and r['categories']['수량'].eq(0).all()
    d['sales']=d['sales'].iloc[:0];r=build_swimwear(d,c,'2026-02-01','2026-02-28');assert pd.isna(r['total']['수량'])


def test_ambiguous_barcode_name_consensus_is_report_only():
    d,c=fixture()
    m=d['master'];m['바코드']='other';m.loc[m['품목코드'].isin(['a','b','d']),'바코드']='123'
    m.loc[m['품목코드'].isin(['a','b']),'품목명']='남성 수영복'
    m.loc[m['품목코드'].eq('d'),'품목명']='남아 수영복'
    s=d['sales'];s['바코드']='';s['품목명']='';s['연결상태']=''
    row=s.loc[s['연결품목코드'].eq('f')].index[0]
    s.loc[row,['바코드','품목명','연결상태','연결품목코드','모델번호']]=['123','남성 수영복','중복 바코드','','']
    before=s.copy(deep=True)
    r=build_swimwear(d,c,'2026-01-01','2026-01-31')
    assert r['total']['수량']==23
    assert r['categories'].set_index('구분')['수량'].to_dict()==dict(zip(GROUPS,[16,4,2,1,0]))
    assert r['products'].query('모델=="A"').iloc[0]['수량']==16
    pd.testing.assert_frame_equal(s,before)
    # Identical name but conflicting categories: cannot resolve.
    m.loc[m['품목코드'].eq('d'),'품목명']='남성 수영복'
    r=build_swimwear(d,c,'2026-01-01','2026-01-31')
    assert r['categories'].query('구분=="미분류"').iloc[0]['수량']==2
    # Same class but different models: category can resolve; ranking cannot.
    m.loc[m['품목코드'].eq('d'),['품목명','소분류']]=['남성 수영복','남 성인']
    r=build_swimwear(d,c,'2026-01-01','2026-01-31')
    assert r['categories'].query('구분=="미분류"').iloc[0]['수량']==0
    assert r['unranked']==1
    assert r['products'].query('모델=="A"').iloc[0]['수량']==14
