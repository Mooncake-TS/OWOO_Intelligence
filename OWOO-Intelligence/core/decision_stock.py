"""Read-only stock overlay and category purchasing guidance for the restored dashboard."""
import numpy as np
import pandas as pd
from .mixed_stock import DAY, FIXED, PARTIAL, ALL_HQ, physical_targets
from .analytics import coverage
from .loader import partnerkey


def corrected_snapshot(snapshot, day, hq):
    """Exact physical quantities replace HQ totals only on the count date.
    Partial counts are lower bounds; uncounted remainder is still ERP, not attributed.
    """
    if pd.isna(day) or pd.Timestamp(day) != DAY or snapshot.empty or hq not in set(snapshot['창고명']):
        return snapshot.copy(), pd.DataFrame()
    out=snapshot.copy(); changes=[]
    for code in sorted(set(FIXED)|set(PARTIAL)|set(ALL_HQ)):
        mask=out['품목코드'].eq(code)&out['창고명'].eq(hq)
        old=out.loc[mask,'재고수량'].sum(min_count=1)
        if code not in FIXED and pd.isna(old):
            if code not in PARTIAL:continue
        target,status=physical_targets(code,old,{})
        if not target:continue
        new=sum(target.values())
        changes.extend({'품목코드':code,'거래처':k,'본사 수량':v,'본사 ERP':old,'근거':status} for k,v in target.items())
        if pd.notna(old) and abs(new-old)<1e-8:continue
        if mask.any():
            idx=out.index[mask];out.loc[idx,'재고수량']=0.;out.loc[idx[0],'재고수량']=new
        else:
            row={'기준일':pd.Timestamp(day),'품목코드':code,'창고명':hq,'재고수량':new}
            out=pd.concat([out,pd.DataFrame([row])],ignore_index=True)
    return out,pd.DataFrame(changes)


def purchase_guidance(sales, stock, master, manifest, blocked, day, cfg, codes):
    """Category-level next calendar year stock gap. Not per-supplier or an order."""
    cols=['대분류','현재 가용재고','연말 이월 전망','내년 예상수요','내년 추가 필요량']
    if pd.isna(day) or 'sales' in blocked or not codes:return pd.DataFrame(columns=cols)
    day=pd.Timestamp(day)
    if not day.is_month_end:return pd.DataFrame(columns=cols)
    uni=master.drop_duplicates('품목코드',keep=False).set_index('품목코드')
    cats=uni.get('대분류',pd.Series('',index=uni.index)).fillna('').astype(str).str.strip()
    selected=sorted(set(cats.reindex(list(codes)).dropna())-{''})
    if not selected:return pd.DataFrame(columns=cols)
    deny={partnerkey(n) for n in [cfg.get('hq_warehouse','본사창고(천안)'),*cfg.get('internal_partners',[]),*cfg.get('excluded_warehouses',[]),'']}
    s=sales.loc[sales['거래일'].le(day)&~sales['내부거래']].copy()
    s=s.loc[~s['창고명'].fillna('').map(partnerkey).isin(deny)]
    cat=s['연결품목코드'].map(cats).fillna('');s['분류']=cat.where(cat.ne(''),s.get('대분류',pd.Series('',index=s.index)).fillna('').astype(str).str.strip())
    s=s.loc[s['분류'].isin(selected)].copy();s['월']=s['거래일'].dt.to_period('M')
    pos=stock.loc[stock['재고수량'].gt(0)].copy();pos['분류']=pos['품목코드'].map(cats)
    available=pos.groupby('분류')['재고수량'].sum()
    # Only covered complete months; do not convert absent sales files to zero.
    months=[m for m in pd.period_range(f'{day.year-1}-01',day.to_period('M'),freq='M') if coverage(manifest,'판매현황',m.start_time,m.end_time.normalize())]
    rows=[]
    for c in selected:
        z=s.loc[s['분류'].eq(c)];rates={}
        for i in range(1,13):
            observations=[]
            for m in months:
                if m.month!=i:continue
                x=z.loc[z['월'].eq(m),'수량'];
                if not x.isna().any():observations.append(max(0.,float(x.sum())))
            rates[i]=np.mean(observations) if observations else np.nan
        annual=sum(rates.values());current=float(available.get(c,0.));carry=max(0,current-sum(rates[i] for i in range(day.month+1,13))) if all(pd.notna(rates[i]) for i in range(day.month+1,13)) else np.nan
        # If there are no stock records for the category, distinguish missing from known zero.
        if not stock['품목코드'].map(cats).eq(c).any():current=carry=np.nan
        need=np.ceil(max(0,annual-carry)) if pd.notna(annual) and pd.notna(carry) else np.nan
        rows.append([c,current,carry,annual,need])
    return pd.DataFrame(rows,columns=cols)
