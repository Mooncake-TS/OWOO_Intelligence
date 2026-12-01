"""Analysis helpers: preserve missing coverage and avoid supplier fan-out."""
import pandas as pd
import numpy as np


def coverage(manifest, kind, start, end):
    days = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq='D')
    if manifest.empty or not len(days): return False
    x = manifest.loc[manifest['자료'].eq(kind) & manifest['상태'].eq('읽음')]
    covered = np.zeros(len(days), dtype=bool)
    for a,b in zip(x['조회시작'],x['조회종료']):
        a,b=pd.to_datetime(a,errors='coerce'),pd.to_datetime(b,errors='coerce')
        if pd.notna(a) and pd.notna(b): covered |= (days>=a)&(days<=b)
    return bool(covered.all())


def monthly(frame, manifest, kind, start, end, field='공급가액', blocked=False):
    out=[]
    for month in pd.period_range(start,end,freq='M'):
        a=max(pd.Timestamp(start),month.start_time); b=min(pd.Timestamp(end),month.end_time.normalize())
        complete=not blocked and coverage(manifest,kind,a,b)
        x=frame[frame['거래일'].between(a,b)] if not frame.empty else frame
        val=x[field].sum(min_count=1) if not x.empty else (0 if complete else np.nan)
        # Partial periods are never represented as complete observations.
        missing=not x.empty and x[field].isna().any()
        status='자료 미등록/불완전' if not complete else '금액/수량 누락 · 잠정' if missing else '완전 조회'
        out.append({'월':str(month),'금액':val if complete else np.nan,'관측금액':val,'상태':status})
    return pd.DataFrame(out)


def supplier_sets(purchase):
    if purchase.empty:return pd.Series(dtype=object)
    z=purchase.loc[purchase['연결품목코드'].ne('') & purchase['거래처통합명'].ne('') & purchase['수량'].gt(0)]
    return z.groupby('연결품목코드')['거래처통합명'].agg(lambda x: tuple(sorted(set(x))))


def supplier_codes(purchase, partner):
    s=supplier_sets(purchase)
    return set(s.index[s.map(lambda x:x==(partner,))]),set(s.index[s.map(lambda x:partner in x and len(x)>1)])


def stock_check(d):
    totals=d['stock_totals']; stock=d['stock']
    if totals.empty or stock.empty:return pd.DataFrame()
    a=totals.groupby('기준일')['합계'].sum(min_count=1).rename('원본 합계열')
    b=stock.groupby('기준일')['재고수량'].sum(min_count=1).rename('창고 합산')
    x=pd.concat([a,b],axis=1);x['차이']=x['창고 합산']-x['원본 합계열'];return x.reset_index()
