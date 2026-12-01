"""Snapshot-based inventory and conditional sell-through, without lot attribution."""
import numpy as np
import pandas as pd
from .analytics import coverage, supplier_sets


def trailing_start(manifest, kind, day):
    day=pd.Timestamp(day).normalize()
    if manifest.empty:return None
    rows=manifest.loc[manifest['자료'].eq(kind)&manifest['상태'].eq('읽음')]
    periods=[]
    for a,b in zip(rows['조회시작'],rows['조회종료']):
        a,b=pd.to_datetime(a,errors='coerce'),pd.to_datetime(b,errors='coerce')
        if pd.notna(a) and pd.notna(b) and a<=day:periods.append((a.normalize(),min(day,b.normalize())))
    start=day+pd.Timedelta(days=1)
    for a,b in sorted(periods, key=lambda v:v[1], reverse=True):
        if b>=start-pd.Timedelta(days=1):start=min(start,a)
    return start if start<=day else None


def _sum(frame, key, field):
    if frame.empty:return pd.Series(dtype=float)
    return frame.groupby(key)[field].sum(min_count=1)


def _interval(frame,a,b):
    if frame.empty:return frame
    return frame.loc[frame['거래일'].gt(a)&frame['거래일'].le(b)]


def inventory_health(d,day,window=180):
    """One row per positive-stock SKU/warehouse; age = sale inactivity, not lot age."""
    day=pd.Timestamp(day).normalize();stock=d['stock'];sales=d['sales'];purchase=d['purchase'];master=d['master']
    if stock.empty:return pd.DataFrame()
    q=stock.loc[stock['기준일'].eq(day)&stock['재고수량'].gt(0)].copy()
    if q.empty:return q
    q=q.groupby(['품목코드','창고명'],as_index=False)['재고수량'].sum()
    if not master.empty:
        cols=['품목코드','품목명','모델번호','COLOR','SIZE','대분류','소분류']
        q=q.merge(master.loc[~master['품목코드'].duplicated(False),cols],on='품목코드',how='left',validate='many_to_one')
    start=None if 'sales' in d['blocked'] else trailing_start(d['manifest'],'판매현황',day)
    q['연속판매조회시작']=start if start is not None else pd.NaT
    q['최종정상판매일']=pd.NaT;q['최근30일순판매량']=np.nan
    if start is not None and not sales.empty:
        s=sales.loc[~sales['내부거래']&sales['연결품목코드'].ne('')&sales['거래일'].between(start,day)].assign(품목코드=lambda x:x['연결품목코드'])
        # Last positive sale, not returns. Include all observed days in the covered interval.
        last=s.loc[s['수량'].gt(0)].groupby(['품목코드','창고명'])['거래일'].max()
        idx=pd.MultiIndex.from_frame(q[['품목코드','창고명']]);q['최종정상판매일']=last.reindex(idx).to_numpy()
        if start<=day-pd.Timedelta(days=29):
            t=s.loc[s['거래일'].ge(day-pd.Timedelta(days=29))];q['최근30일순판매량']=_sum(t,['품목코드','창고명'],'수량').reindex(idx).fillna(0).to_numpy()
    q['미판매확인일수']=(day-q['최종정상판매일']).dt.days
    if start is not None:q['미판매확인일수']=q['미판매확인일수'].fillna((day-start).days+1)
    q['판매이력구분']=np.select([q['최종정상판매일'].notna(),q['미판매확인일수'].notna()],['조회 내 판매 확인','연속 조회 내 판매 없음'],default='조회 불충분')
    q['관리구분']=np.select([q['미판매확인일수'].ge(window),q['미판매확인일수'].notna()],['장기 미판매 검토','기타'],default='판단 유보')
    q['최근30일기준커버일수']=q['재고수량'].div(q['최근30일순판매량'].where(q['최근30일순판매량'].gt(0))/30)
    q['참고조달단가']=np.nan
    if not purchase.empty and 'purchase' not in d['blocked']:
        p=purchase.loc[purchase['거래일'].le(day)&purchase['수량'].gt(0)&purchase['공급가액'].gt(0)&purchase['연결품목코드'].ne('')&~purchase['원가검토']&purchase['원가상태'].eq('비교상 특이사항 없음')]
        a=_sum(p,'연결품목코드','공급가액');b=_sum(p,'연결품목코드','수량');q['참고조달단가']=q['품목코드'].map(a.div(b))
    q['참고재고원가']=q['재고수량']*q['참고조달단가']
    return q


def sellthrough(d,a,b):
    """Conditional bounds for observed period, no actual lot or supplier attribution.
    All warehouses as exported; missing snapshot SKU or negative positions are not assumed zero.
    Opening snapshot EOD, receipts and exits in (a,b]. Transfers cancel only in assumed same scope.
    """
    a,b=pd.Timestamp(a),pd.Timestamp(b);tot=d['stock_totals'];master=d['master']
    if tot.empty or a>=b:return pd.DataFrame(),False,0
    opening=tot.loc[tot['기준일'].eq(a)].set_index('품목코드')['합계'];closing=tot.loc[tot['기준일'].eq(b)].set_index('품목코드')['합계']
    frames={k:_interval(d[k],a,b) for k in ('purchase','sales','self_use','disposal','transfer')}
    kinds={'purchase':'매입현황','sales':'판매현황','self_use':'자가사용','disposal':'폐기현황','transfer':'창고이동'}
    complete=all(k not in d['blocked'] and coverage(d['manifest'],v,a+pd.Timedelta(days=1),b) for k,v in kinds.items()) and 'stock' not in d['blocked']
    # Global unresolved rows are reported; bounds remain conditional, not verified facts.
    unresolved=sum(int(x['연결품목코드'].eq('').sum()) for x in frames.values() if not x.empty)
    cols={};bad=set()
    for k,x in frames.items():
        if x.empty:continue
        y=x.loc[x['연결품목코드'].ne('')]
        bad.update(y.loc[y['수량'].isna()|y['수량'].lt(0),'연결품목코드'])
        if k=='sales':
            cols['정상판매']=_sum(y.loc[~y['내부거래']],'연결품목코드','수량');cols['내부반출']=_sum(y.loc[y['내부거래']],'연결품목코드','수량')
        elif k!='transfer':cols[{'purchase':'조달','self_use':'자가사용','disposal':'폐기'}[k]]=_sum(y,'연결품목코드','수량')
    index=opening.index.union(closing.index)
    for series in cols.values():index=index.union(series.index)
    r=pd.DataFrame(index=index);r.index.name='품목코드';r['기초']=opening;r['기말']=closing
    for n in ['조달','정상판매','내부반출','자가사용','폐기']:r[n]=cols.get(n,pd.Series(dtype=float)).reindex(index).fillna(0)
    r['계산기말']=r['기초']+r['조달']-r[['정상판매','내부반출','자가사용','폐기']].sum(axis=1);r['수불차이']=r['기말']-r['계산기말']
    stock=d['stock'];negative=set(stock.loc[stock['기준일'].isin([a,b])&stock['재고수량'].lt(0),'품목코드']) if not stock.empty else set()
    bad.update(negative)
    # Per-SKU reported total must match its warehouse sum, not only the aggregate.
    if not stock.empty:
        for date,report in [(a,opening),(b,closing)]:
            by=stock.loc[stock['기준일'].eq(date)].groupby('품목코드')['재고수량'].sum()
            actual=by.reindex(report.index).fillna(0)
            bad.update(report.index[(actual-report).abs().gt(1e-6)])
    good=complete & r['기초'].ge(0)&r['기말'].ge(0)&r['조달'].gt(0)&r['수불차이'].abs().lt(1e-6)&~r.index.isin(bad)
    r['추정최소판매량']=np.maximum(0,r['정상판매']-r['기초']).where(good)
    r['추정최대판매량']=np.minimum(r['정상판매'],r['조달']).where(good)
    r['추정최소판매율(%)']=100*r['추정최소판매량'].div(r['조달']);r['추정최대판매율(%)']=100*r['추정최대판매량'].div(r['조달'])
    r['평가상태']=np.select([~r['조달'].gt(0),pd.Series(not complete,index=r.index),r['기초'].isna()|r['기말'].isna(),r.index.isin(bad),r['수불차이'].abs().ge(1e-6),good],['당기 조달 없음','조회기간 불완전','스냅샷 품목 부재/공란','음수재고·수량 이상·합계 차이','수불 불일치','조건부 추정 가능'],default='판단 유보')
    r=r.reset_index()
    if not master.empty:r=r.merge(master.loc[~master['품목코드'].duplicated(False),['품목코드','품목명','모델번호','대분류','소분류']],on='품목코드',how='left',validate='one_to_one')
    if not d['purchase'].empty:
        sets=supplier_sets(d['purchase']);r['관측조달처']=r['품목코드'].map(sets).map(lambda v:' / '.join(v) if isinstance(v,tuple) else '미확정');r['조달처수']=r['품목코드'].map(sets.map(len)).fillna(0).astype(int)
    else:r['관측조달처']='미확정';r['조달처수']=0
    return r,complete,unresolved
