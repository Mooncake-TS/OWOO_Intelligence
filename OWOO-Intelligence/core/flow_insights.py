"""Supplier flow display and seasonal inventory projection helpers (no lot attribution)."""
import re
import numpy as np
import pandas as pd
from .analytics import coverage


def display_name(name, size=''):
    name=str(name or '').strip()
    size=str(size or '').strip()
    if size and size.lower() not in ('nan','none','0','zzz'):
        size=re.sub(r'\.0$','',size)
        name=re.sub(r'\s*\[\s*'+re.escape(size)+r'\s*\]\s*$', '', name, flags=re.I)
        name=re.sub(r'\s*\(\s*'+re.escape(size)+r'\s*\)\s*$', '', name, flags=re.I)
    return name.strip()


def names_for_models(sku, master):
    """Keep the SKU/model identity; clean only an explicitly matching size suffix."""
    s=sku[['모델','상품명']].copy()
    sizes=master['SIZE'].reindex(s.index).fillna('') if 'SIZE' in master else pd.Series('',index=s.index)
    s['이름']=[display_name(n,v) for n,v in zip(s['상품명'],sizes)]
    # Prefer the most frequent cleaned name, never the first size variant.
    names=s.groupby('모델')['이름'].agg(lambda q: sorted(q.tolist(),key=lambda v:(-q.eq(v).sum(),len(v),v))[0])
    names=names.where(names.ne(''),pd.Series(names.index,index=names.index))
    duplicates=names.duplicated(False)
    names.loc[duplicates]=[f'{v} ({k})' for k,v in names.loc[duplicates].items()]
    return names


def paired_prices(frame, key='연결품목코드'):
    if frame.empty:return pd.Series(dtype=float)
    x=frame.loc[frame['수량'].gt(0)&frame['공급가액'].gt(0)]
    g=x.groupby(key)[['수량','공급가액']].sum()
    return g['공급가액']/g['수량']


def profit_estimates(sales, stock, purchase_prices, sale_prices, sales_complete):
    """Matched SKU subsets only; unknown price/amount never substituted with zero."""
    y=sales.copy();z=stock.copy()
    y['단가']=y['연결품목코드'].map(purchase_prices) if '연결품목코드' in y else np.nan
    ok=y['수량'].notna()&y['공급가액'].notna()&y['단가'].notna() if not y.empty else pd.Series(False,index=y.index)
    known=y.loc[ok]; cost=(known['수량']*known['단가']).sum(min_count=1) if len(known) else np.nan
    rev=known['공급가액'].sum(min_count=1) if len(known) else np.nan
    positive=z.loc[z['재고수량'].gt(0)].copy() if not z.empty else z
    positive['예상단가']=positive['품목코드'].map(sale_prices) if '품목코드' in positive else np.nan
    valid=positive['예상단가'].notna()&positive['참고단가'].notna()
    q=positive.loc[valid]; stock_rev=(q['재고수량']*q['예상단가']).sum(min_count=1);stock_cost=(q['재고수량']*q['참고단가']).sum(min_count=1)
    absq=y['수량'].abs().sum() if not y.empty else 0.; covered=known['수량'].abs().sum() if not known.empty else 0.
    total=positive['재고수량'].sum(); priced=q['재고수량'].sum()
    return {'추정판매원가':cost,'추정실현이익':rev-cost,'실현이익률':(rev-cost)/rev if pd.notna(rev) and rev>0 else np.nan,'재고예상매출':stock_rev,'재고예상이익':stock_rev-stock_cost,'이익산정매출':rev,'예상매출대응원가':stock_cost,'판매원가적용수량':covered,'판매원가대상수량':absq,'재고예상적용수량':priced,'재고예상대상수량':total,'판매금액완전':sales_complete and bool(ok.all())}


def seasonal_projection(sales, stock, manifest, blocked, day, codes, horizon=36):
    """As-of snapshot, seasonal per-SKU monthly demand; no new receipts/redistribution constraints.
    Positive warehouse stock is simulated without offsetting negative balances. Unobserved
    months or missing quantities are not treated as zero. No-sales SKUs stay unsold.
    """
    blank={'curve':pd.DataFrame(columns=['월','예상잔량','예상소진','라벨']),'comparison':pd.DataFrame(columns=['월','연도','수량']),'positive':0.,'negative':0.,'unknown':0.,'no_demand':0.,'remaining':np.nan,'months90':None,'months100':None,'year':None,'basis':'재고 자료 없음','horizon':horizon}
    if pd.isna(day) or stock.empty:return blank
    day=pd.Timestamp(day).normalize(); positive=stock.loc[stock['재고수량'].gt(0)].groupby('품목코드')['재고수량'].sum();negative=-stock.loc[stock['재고수량'].lt(0),'재고수량'].sum()
    blank.update(positive=float(positive.sum()),negative=float(negative),year=day.year)
    if positive.empty or 'sales' in blocked:return blank
    last=day.to_period('M') if day.is_month_end else day.to_period('M')-1
    first=pd.Period(f'{day.year-1}-01',freq='M')
    months=[m for m in pd.period_range(first,last,freq='M') if coverage(manifest,'판매현황',m.start_time,m.end_time.normalize())]
    s=sales.loc[sales['연결품목코드'].isin(codes)&sales['거래일'].le(day)&~sales['내부거래']].copy() if not sales.empty else sales.copy()
    if not s.empty:s['월']=s['거래일'].dt.to_period('M')
    profiles={};comparison=[]
    # Full monthly coverage is common to all SKUs, but quantity-null SKUs are unavailable for that month.
    for m in months:
        x=s.loc[s['월'].eq(m)] if not s.empty else s
        g=x.groupby('연결품목코드')['수량'].sum(min_count=1) if not x.empty else pd.Series(dtype=float)
        bad=set(x.loc[x['수량'].isna(),'연결품목코드']) if not x.empty else set()
        arr=g.reindex(positive.index,fill_value=0.).clip(lower=0);arr.loc[arr.index.isin(bad)]=np.nan
        profiles[m]=arr
        comparison.append({'월':m.month,'연도':str(m.year),'수량':x['수량'].sum(min_count=1) if not x.empty else 0.})
    blank['comparison']=pd.DataFrame(comparison,columns=['월','연도','수량'])
    if not profiles:return blank
    demand=pd.DataFrame(profiles)
    monthly=pd.DataFrame({i:demand[[m for m in months if m.month==i]].mean(axis=1,skipna=True) if any(m.month==i for m in months) else np.nan for i in range(1,13)},index=positive.index)
    unknown=monthly.isna().any(axis=1);no_demand=~unknown&monthly.sum(axis=1).le(0)
    remain=positive.astype(float).copy();rows=[{'월':str(day.date()),'예상잔량':float(remain.sum()),'예상소진':0.,'라벨':'기준일'}];m90=m100=None
    for i in range(1,horizon+1):
        m=day.to_period('M')+i
        rate=monthly[m.month].where(~unknown,0.).fillna(0.)
        remain=(remain-rate).clip(lower=0)
        total=float(remain.sum());sold=float(positive.sum()-total)
        rows.append({'월':str(m),'예상잔량':total,'예상소진':sold,'라벨':f'{total:,.0f}개'})
        if m90 is None and total<=positive.sum()*.1:m90=str(m)
        if m100 is None and total<=1e-8:m100=str(m)
    blank.update(curve=pd.DataFrame(rows),unknown=float(positive[unknown].sum()),no_demand=float(positive[no_demand].sum()),remaining=float(remain.sum()),months90=m90,months100=m100,basis=f'{first.year}~{day.year}년 중 재고 기준일까지 완전 조회된 {len(months)}개월 · 동일 월 평균 · 품목별 계산')
    return blank
