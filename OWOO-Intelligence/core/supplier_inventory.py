"""Quantity-only supplier analysis; observed related sales != lot sell-through.
FIFO is a conditional all-exported-warehouse simulation, never a real lot trace.
"""
from collections import deque
import numpy as np
import pandas as pd
from .analytics import coverage, monthly, supplier_sets

KINDS={'purchase':'매입현황','sales':'판매현황','self_use':'자가사용','disposal':'폐기현황','transfer':'창고이동'}
DAYS=(30,60,90,120,180)

def candy_codes(master):
    return set(master.loc[master['소분류'].astype(str).str.strip().eq('사탕'),'품목코드']) if not master.empty else set()

def quantity_filter(frame,excluded):
    if frame.empty:return frame.copy()
    return frame.loc[~frame['연결품목코드'].isin(excluded)&~frame.get('소분류',pd.Series('',index=frame.index)).astype(str).str.strip().eq('사탕')].copy()

def interval(frame,a,b):
    return frame.loc[frame['거래일'].between(a,b)] if not frame.empty else frame

def qty(frame):
    return frame['수량'].sum(min_count=1) if not frame.empty else 0.

def ratio(s,p):return 100*s/p if pd.notna(s) and pd.notna(p) and p>0 else np.nan

def summary(d,a,b,category='전체',subcategory='전체'):
    excluded=candy_codes(d['master']);p=quantity_filter(d['purchase'],excluded);s=quantity_filter(d['sales'],excluded)
    if not s.empty:s=s.loc[~s['내부거래']]
    sets=supplier_sets(p.loc[p['거래일'].le(b)] if not p.empty else p)
    def filt(x):
        for col,v in [('대분류',category),('소분류',subcategory)]:
            if v!='전체' and not x.empty:x=x.loc[x[col].eq(v)]
        return interval(x,a,b)
    pp,ss=filt(p),filt(s)
    if not pp.empty:
        pp=pp.assign(분석거래처=pp['거래처통합명'].replace('','미확정'))
    if not ss.empty:
        def label(code):
            v=sets.get(code,());return v[0] if len(v)==1 else '복수 조달처 (공통)' if len(v)>1 else '조달처 미확정'
        ss=ss.assign(분석거래처=ss['연결품목코드'].map(label))
    rows=[]
    names=set(pp['분석거래처']) if not pp.empty else set()
    names.update(ss['분석거래처'] if not ss.empty else [])
    for name in sorted(names):
        x=pp.loc[pp['분석거래처'].eq(name)] if not pp.empty else pp
        y=ss.loc[ss['분석거래처'].eq(name)] if not ss.empty else ss
        shared_rows=x.loc[x['연결품목코드'].map(lambda c:len(sets.get(c,()))>1)] if not x.empty else x
        shared=qty(shared_rows)
        # Ratio only on comparable single-observed-source product cohort; never divide all receipts by exclusive sales.
        rows.append({'거래처':name,'순조달수량':qty(x),'복수조달 품목 순조달':shared,'관련 순판매 (중복 제거)':qty(y),'판매/매입(%)':ratio(qty(y),qty(x)) if name not in ('복수 조달처 (공통)','조달처 미확정','미확정') and shared_rows.empty and (x.empty or (x['연결품목코드'].ne('').all() and x['수량'].notna().all())) and (y.empty or y['수량'].notna().all()) and not {'purchase','sales'} & d['blocked'] and coverage(d['manifest'],'매입현황',a,b) and coverage(d['manifest'],'판매현황',a,b) else np.nan})
    table=pd.DataFrame(rows,columns=['거래처','순조달수량','복수조달 품목 순조달','관련 순판매 (중복 제거)','판매/매입(%)'])
    if not table.empty:table=table.sort_values('순조달수량',ascending=False)
    return pp,ss,sets,table

def monthly_qty(d,p,s,a,b):
    out=[]
    for k,x,label in [('purchase',p,'매입'),('sales',s,'판매')]:
        z=monthly(x,d['manifest'],KINDS[k],a,b,field='수량',blocked=k in d['blocked']);z=z.rename(columns={'금액':'수량','관측금액':'관측수량'});z['구분']=label;out.append(z)
    z=pd.concat(out,ignore_index=True)
    # A cumulative series is unknown after the first uncovered or missing-value interval.
    z['누적수량']=z.groupby('구분')['수량'].transform(lambda x:x.cumsum(skipna=False))
    return z

def item_detail(d,p,s,sets,partner):
    x=p.loc[p['거래처통합명'].eq(partner)] if not p.empty else p
    codes=set(x['연결품목코드'])-{''} if not x.empty else set()
    y=s.loc[s['연결품목코드'].isin(codes)] if not s.empty else s
    if not codes:return x,y,pd.DataFrame()
    m=d['master'].drop_duplicates('품목코드',keep=False).set_index('품목코드')
    pqty=x.groupby('연결품목코드')['수량'].sum(min_count=1);sqty=y.groupby('연결품목코드')['수량'].sum(min_count=1)
    z=m.reindex(sorted(codes))[['품목명','모델번호','COLOR','SIZE','대분류','소분류']].copy()
    z['순매입']=pqty.reindex(z.index);z['관련 순판매']=sqty.reindex(z.index).where(sqty.reindex(z.index).notna()|z.index.isin(sqty.index),0)
    z['관측조달처수']=[len(sets.get(c,())) for c in z.index];z['판매/매입(%)']=100*z['관련 순판매'].div(z['순매입'].where(z['순매입'].gt(0)&z['관측조달처수'].eq(1)))
    if 'sales' in d['blocked']:z['관련 순판매']=np.nan;z['판매/매입(%)']=np.nan
    z['조달처 구분']=np.where(z['관측조달처수'].gt(1),'복수 조달처 · 관련 판매만','단독 관측 · 실제 귀속 미확정')
    return x,y,z.reset_index().sort_values('순매입',ascending=False)

def fifo(d,a,b,category='전체',subcategory='전체'):
    """Use latest opening snapshot strictly before cohort start, and observed events through cutoff.
    Exclude invalid SKUs rather than invent missing opening, returns, or shortages.
    Match each available subsequent snapshot before cutoff for conditional validation.
    """
    a,b=pd.Timestamp(a),pd.Timestamp(b);tot=d['stock_totals'];stock=d['stock'];meta={'기초기준일':None,'사유':'','미연결행':0,'판단유보품목':0,'대상품목':0}
    empty=pd.DataFrame(columns=['품목코드','거래처','매입일','매입수량','정상판매량','기타반출량','추정잔량']+[f'{t}일판매량' for t in DAYS])
    if tot.empty or 'stock' in d['blocked']:meta['사유']='기초재고 자료 없음';return empty,meta
    dates=sorted(pd.Timestamp(v) for v in tot['기준일'].unique() if pd.Timestamp(v)<=b)
    before=[v for v in dates if v<=a]; same_day=bool(a in dates)
    if not before:meta['사유']='분석 시작일 이전 기초재고 없음';return empty,meta
    start=before[-1];meta['기초기준일']=str(start.date());meta['기초일매입제외']=same_day
    if start>=b:meta['사유']='기초재고 이후 거래 관측기간 없음';return empty,meta
    if not all(k not in d['blocked'] and coverage(d['manifest'],v,start+pd.Timedelta(days=1),b) for k,v in KINDS.items()):meta['사유']='기초재고 이후 거래 조회기간 불완전';return empty,meta
    excluded=candy_codes(d['master']);frames={k:quantity_filter(interval(d[k],start+pd.Timedelta(days=1),b),excluded) for k in KINDS}
    p=frames['purchase']; cohort=interval(p,a,b)
    for col,v in [('대분류',category),('소분류',subcategory)]:
        if v!='전체' and not cohort.empty:cohort=cohort.loc[cohort[col].eq(v)]
    if cohort.empty:return empty,meta
    codes=set(cohort.loc[cohort['수량'].gt(0),'연결품목코드'])-{''};meta['대상품목']=len(codes)
    bad=set();events=[]
    for k,x in frames.items():
        if x.empty:continue
        meta['미연결행']+=int(x['연결품목코드'].eq('').sum());x=x.loc[x['연결품목코드'].isin(codes)]
        bad.update(x.loc[x['수량'].isna()|x['수량'].lt(0),'연결품목코드'])
        if k=='transfer':continue
        z=x.loc[x['수량'].gt(0),['연결품목코드','거래일','수량']].copy();z['종류']=k;z['거래처']=''
        if k=='purchase':z['거래처']=x.loc[z.index,'거래처통합명'];bad.update(z.loc[z['거래처'].eq(''),'연결품목코드'])
        if k=='sales':z.loc[x.loc[z.index,'내부거래'],'종류']='internal'
        events.append(z)
    if not events:return empty,meta
    if not p.empty:
        multi=p.loc[p['수량'].gt(0)].groupby(['연결품목코드','거래일'])['거래처통합명'].nunique();bad.update(multi[multi.gt(1)].index.get_level_values(0))
    checks=[v for v in dates if start<=v<=b];opening=tot.loc[tot['기준일'].eq(start)]
    for date in checks:
        r=tot.loc[tot['기준일'].eq(date)&tot['품목코드'].isin(codes)];w=stock.loc[stock['기준일'].eq(date)&stock['품목코드'].isin(codes)] if not stock.empty else stock
        bad.update(r.loc[r['품목코드'].duplicated(False)|r['합계'].isna()|r['합계'].lt(0),'품목코드']);bad.update(w.loc[w['재고수량'].lt(0)|w['재고수량'].isna(),'품목코드'] if not w.empty else [])
        if not w.empty:
            actual=w.groupby('품목코드')['재고수량'].sum();bad.update(r.loc[(r['품목코드'].map(actual).fillna(0)-r['합계']).abs().gt(1e-6),'품목코드'])
    snapshots={date:tot.loc[tot['기준일'].eq(date)].drop_duplicates('품목코드',keep=False).set_index('품목코드')['합계'] for date in checks}
    # All outflows consume FIFO; on same day receipts are available first, non-sale outflows first.
    z=pd.concat(events,ignore_index=True);z['순서']=z['종류'].map({'purchase':0,'internal':1,'self_use':1,'disposal':1,'sales':2});z=z.groupby(['연결품목코드','거래일','순서','종류','거래처'],as_index=False)['수량'].sum().sort_values(['연결품목코드','거래일','순서','거래처'])
    rows=[];skipped=0
    for code,g in z.groupby('연결품목코드',sort=False):
        base=snapshots[start].get(code,np.nan)
        if code in bad or pd.isna(base) or base<0:skipped+=1;continue
        q=deque();local=[];balance=float(base);valid=True;pending=iter(checks[1:]);nextcheck=next(pending,None)
        if base>0:q.append([float(base),None])
        for day,dayrows in g.groupby('거래일',sort=False):
            while nextcheck is not None and nextcheck<day:
                snap=snapshots[nextcheck].get(code,np.nan)
                if pd.isna(snap) or abs(snap-balance)>1e-6:valid=False
                nextcheck=next(pending,None)
            for ev in dayrows[['수량','종류','거래처']].itertuples(index=False,name=None):
                n=float(ev[0]);kind=ev[1]
                if kind=='purchase':
                    lot=None
                    if day>=a:
                        lot={'품목코드':code,'거래처':ev[2],'매입일':day,'매입수량':n,'정상판매량':0.,'기타반출량':0.,'추정잔량':n,**{f'{t}일판매량':0. for t in DAYS}};local.append(lot)
                    q.append([n,lot]);balance+=n
                else:
                    balance-=n
                    while n>1e-8 and q:
                        cur=q[0];take=min(n,cur[0]);cur[0]-=take;n-=take;lot=cur[1]
                        if lot is not None:
                            lot['추정잔량']-=take
                            if kind=='sales':
                                lot['정상판매량']+=take;age=(day-lot['매입일']).days
                                for t in DAYS:
                                    if age<=t:lot[f'{t}일판매량']+=take
                            else:lot['기타반출량']+=take
                        if cur[0]<=1e-8:q.popleft()
                    if n>1e-8:valid=False
            if not valid:break
        while valid and nextcheck is not None:
            snap=snapshots[nextcheck].get(code,np.nan)
            if pd.isna(snap) or abs(snap-balance)>1e-6:valid=False
            nextcheck=next(pending,None)
        if valid:rows.extend(local)
        else:skipped+=1
    meta['판단유보품목']=len(codes)-len({r['품목코드'] for r in rows});meta['검증기준일']=str(checks[-1].date());meta['사유']='조건부 FIFO · 원본 전체 창고 범위 가정'
    out=pd.DataFrame(rows,columns=empty.columns)
    if not out.empty:
        for t in DAYS:out.loc[(b-out['매입일']).dt.days<t,f'{t}일판매량']=np.nan
    return out,meta

def cohort_table(lots):
    if lots.empty:return pd.DataFrame()
    z=lots.assign(매입월=lots['매입일'].dt.strftime('%Y-%m'));rows=[]
    for month,g in z.groupby('매입월'):
        row={'매입월':month,'추정대상 매입수량':g['매입수량'].sum()}
        for t in DAYS:
            mature=g.loc[g[f'{t}일판매량'].notna()];row[f'{t}일(%)']=ratio(qty_col(mature,f'{t}일판매량'),qty_col(mature,'매입수량'));row[f'{t}일 대상수량']=qty_col(mature,'매입수량')
        rows.append(row)
    return pd.DataFrame(rows)

def qty_col(x,col):return x[col].sum(min_count=1) if not x.empty else 0.
