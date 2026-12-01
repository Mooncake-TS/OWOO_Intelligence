"""Historical stock-based planning scenarios, not live or approved purchase orders."""
import numpy as np
import pandas as pd
from .analytics import coverage, supplier_sets
from .inventory_analytics import sellthrough


def _demand_dates(day, window, horizon, method):
    day = pd.Timestamp(day).normalize()
    if method == '전년 동일 예정기간':
        a = day + pd.Timedelta(days=1) - pd.DateOffset(years=1)
        return a, a + pd.Timedelta(days=horizon-1)
    return day - pd.Timedelta(days=window-1), day


def planning(d, day, warehouses, lead=7, safety=7, review=14, window=30,
             method='최근 판매속도'):
    """Sparse SKU x warehouse scenario. Zero only for SKU in reported snapshot and existing warehouse.
    Demand is observed external net sales; no assumed incoming orders or internal demand.
    Transfer allocations consume each donor's surplus once, never below its target.
    """
    day = pd.Timestamp(day).normalize()
    if min(lead, safety, review) < 0 or review < 1 or window < 1:
        raise ValueError('일수 설정 오류')
    horizon=lead+safety+review
    a,b=_demand_dates(day,window,horizon,method)
    info={'start':a,'end':b,'complete':False,'unresolved':0,'missing_qty':0}
    empty=(pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),info)
    if not warehouses or d['stock'].empty or d['stock_totals'].empty or 'stock' in d['blocked']:
        return empty
    snap=d['stock'].loc[d['stock']['기준일'].eq(day)]
    wh=list(dict.fromkeys(warehouses)); available=set(snap['창고명'])
    if not set(wh)<=available:return empty
    tot=d['stock_totals'].loc[d['stock_totals']['기준일'].eq(day)]
    if tot.empty or tot['품목코드'].duplicated().any():return empty
    reported=tot.set_index('품목코드')['합계']
    sums=snap.groupby('품목코드')['재고수량'].sum(min_count=1)
    ok=reported.notna() & (sums.reindex(reported.index).fillna(0)-reported).abs().le(1e-6)
    good_codes=set(ok.index[ok]);observed=set(reported.index)
    master=d['master']; known=set(master.loc[~master['품목코드'].duplicated(False),'품목코드']) if not master.empty else set()
    stock=snap.loc[snap['창고명'].isin(wh)].groupby(['품목코드','창고명'],as_index=False)['재고수량'].sum(min_count=1)
    sales=d['sales'];complete='sales' not in d['blocked'] and coverage(d['manifest'],'판매현황',a,b)
    info['complete']=complete
    bad=set();demand=pd.DataFrame(columns=['품목코드','창고명','관측순판매'])
    if not sales.empty:
        s=sales.loc[sales['거래일'].between(a,b)&sales['창고명'].isin(wh)&~sales['내부거래']].copy()
        un=s['연결품목코드'].eq('');info['unresolved']=int(un.sum());info['missing_qty']=int(s['수량'].isna().sum())
        if '바코드' in s and '바코드' in master:
            bad.update(master.loc[master['바코드'].ne('')&master['바코드'].isin(s.loc[un,'바코드']),'품목코드'])
        bad.update(s.loc[~un&s['수량'].isna(),'연결품목코드'])
        s=s.loc[~un].rename(columns={'연결품목코드':'sku'})
        demand=s.groupby(['sku','창고명'],as_index=False)['수량'].sum(min_count=1).rename(columns={'sku':'품목코드','수량':'관측순판매'})
    # Negative positions at any selected warehouse prevent SKU-level pooled recommendations.
    bad.update(stock.loc[stock['재고수량'].lt(0)|stock['재고수량'].isna(),'품목코드'])
    r=stock.merge(demand,on=['품목코드','창고명'],how='outer',validate='one_to_one')
    if r.empty:return empty
    r['재고수량']=r['재고수량'].where(r['재고수량'].notna()|~r['품목코드'].isin(observed),0)
    # Include only rows with activity or positive/negative stock (zero sentinels are not demand).
    r=r.loc[r['재고수량'].ne(0)|r['관측순판매'].notna()].copy()
    if r.empty:return empty
    r['관측순판매']=r['관측순판매'].fillna(0)
    bad.update(r.loc[r['관측순판매'].lt(0),'품목코드'])
    r['평가가능']=complete & r['품목코드'].isin(good_codes&known) & ~r['품목코드'].isin(bad) & r['재고수량'].notna()
    r['평가상태']=np.select([np.full(len(r),not complete),~r['품목코드'].isin(observed),~r['품목코드'].isin(good_codes&known),r['품목코드'].isin(bad),r['평가가능']],['판매기간 불완전','스냅샷 품목 미확인','재고합계/상품 확인 필요','음수/수량 누락/바코드 검토','조건부 검토'],default='판단 유보')
    r['일평균수요']=r['관측순판매'].div((b-a).days+1).where(r['평가가능'])
    r['재고커버일']=r['재고수량'].div(r['일평균수요'].where(r['일평균수요'].gt(0)))
    r['재발주기준']=np.ceil(r['일평균수요']*(lead+safety));r['목표재고']=np.ceil(r['일평균수요']*horizon)
    r['부족량']= (r['목표재고']-r['재고수량']).clip(lower=0)
    r['여유량']= (r['재고수량']-r['목표재고']).clip(lower=0)
    # Keep discrete quantity conservatively rounded down for transfers.
    r['재배치입고']=0.;r['재배치출고']=0.;moves=[]
    eligible=r.loc[r['평가가능']]
    move_codes=set(eligible.loc[eligible['여유량'].ge(1),'품목코드']) & set(eligible.loc[eligible['부족량'].ge(1),'품목코드'])
    for sku,g in eligible.loc[eligible['품목코드'].isin(move_codes)].groupby('품목코드',sort=False):
        donors=[[i,float(np.floor(row['여유량']))] for i,row in g.loc[g['여유량'].ge(1)].sort_values('여유량',ascending=False).iterrows()]
        if not donors:continue
        receivers=g.loc[g['부족량'].ge(1)].sort_values(['재고커버일','부족량'],ascending=[True,False],na_position='last')
        pos=0
        for i,row in receivers.iterrows():
            need=float(np.floor(row['부족량']))
            while need>0 and pos<len(donors):
                j,avail=donors[pos];q=min(need,avail)
                if q>0:
                    moves.append({'품목코드':sku,'출고창고':r.at[j,'창고명'],'입고창고':row['창고명'],'이동검토량':q})
                    r.at[j,'재배치출고']+=q;r.at[i,'재배치입고']+=q;need-=q;donors[pos][1]-=q
                if donors[pos][1]<1:pos+=1
    r['재배치후부족량']=(r['부족량']-r['재배치입고']).clip(lower=0)
    r['우선순위']=np.select([~r['평가가능'],r['재배치후부족량'].gt(0)&r['일평균수요'].gt(0)&(r['재고수량']+r['재배치입고']).le(r['일평균수요']*lead),r['재배치후부족량'].gt(0)&(r['재고수량']+r['재배치입고']).le(r['재발주기준']),r['재배치입고'].gt(0),r['재배치후부족량'].gt(0)],['판단 유보','긴급 조달 검토','조달 검토','재배치 우선','목표재고 미달'],default='유지/수요 미관측')
    g=r.assign(_urgent=r['우선순위'].eq('긴급 조달 검토'),_review=r['우선순위'].eq('조달 검토')).groupby('품목코드')
    z=g.agg(관측순판매=('관측순판매','sum'),평가가능=('평가가능','all'),재배치량=('재배치입고','sum'),긴급창고수=('_urgent','sum'),조달검토창고수=('_review','sum'))
    z=z.join(g[['재고수량','부족량','재배치후부족량']].sum(min_count=1).rename(columns={'재고수량':'선택창고재고','재배치후부족량':'조달검토량'})).reset_index()
    z.loc[~z['평가가능'],['부족량','조달검토량']]=np.nan
    z['우선순위']=np.select([~z['평가가능'],z['긴급창고수'].gt(0),z['조달검토창고수'].gt(0),z['재배치량'].gt(0),z['조달검토량'].gt(0)],['판단 유보','긴급 조달 검토','조달 검토','재배치 우선','목표재고 미달'],default='유지/수요 미관측')
    sets=pd.Series(dtype=object)
    # Only observed suppliers up to snapshot; do not use future receipts.
    if not d['purchase'].empty:sets=supplier_sets(d['purchase'].loc[d['purchase']['거래일'].le(day)])
    z['관측조달처']=z['품목코드'].map(sets).map(lambda x:' / '.join(x) if isinstance(x,tuple) else '미확정')
    move=pd.DataFrame(moves,columns=['품목코드','출고창고','입고창고','이동검토량'])
    if not master.empty:
        meta=master.loc[~master['품목코드'].duplicated(False),[c for c in ['품목코드','품목명','모델번호','COLOR','SIZE','대분류','소분류'] if c in master]]
        z=z.merge(meta,on='품목코드',how='left',validate='one_to_one');r=r.merge(meta,on='품목코드',how='left',validate='many_to_one');move=move.merge(meta,on='품목코드',how='left',validate='many_to_one')
    return z,r,move,info


def purchase_review(d,a,b,low=40,high=90):
    r,complete,unresolved=sellthrough(d,a,b)
    if r.empty:return r,complete,unresolved
    r=r.loc[r['조달'].gt(0)].copy();good=r['평가상태'].eq('조건부 추정 가능')
    r['전체공급대비판매율(%)']=100*r['정상판매'].div((r['기초']+r['조달']).where(good))
    r['평가']=np.select([~good,r['기말'].eq(0)&r['정상판매'].gt(0),r['추정최대판매율(%)'].le(low)&r['기말'].gt(0),r['추정최소판매율(%)'].ge(high)&r['기말'].gt(0)],['판단 유보','과소 조달 의심','과다 조달 검토','높은 판매율/잔량 존재'],default='추가 검토')
    return r,complete,unresolved
