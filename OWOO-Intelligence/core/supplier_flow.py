"""Supplier-centred observed product flow; not a lot ledger or stock reconciliation."""
import numpy as np
import pandas as pd
from .analytics import coverage, monthly, supplier_sets
from .supplier_inventory import candy_codes, quantity_filter, interval


def total(x, field, complete=True):
    if x.empty: return 0.0 if complete else np.nan
    return x[field].sum(min_count=1)


def grouped(x, key, fields):
    if x.empty: return pd.DataFrame(columns=[key,*fields])
    z=x[[key,*fields]].copy(); z[key]=z[key].fillna('').replace('', '미분류')
    return z.groupby(key,as_index=False)[fields].sum(min_count=1)


def build_flow(d, cfg, partner, a, b, exclude_candy=True):
    a,b=pd.Timestamp(a),pd.Timestamp(b)
    excluded=candy_codes(d['master']) if exclude_candy else set()
    def filtered(x): return quantity_filter(x,excluded) if exclude_candy else x
    p=filtered(d['purchase']); s=filtered(d['sales']); t=filtered(d['transfer'])
    x=interval(p,a,b); x=x.loc[x['거래처통합명'].eq(partner)] if not x.empty else x
    codes=set(x['연결품목코드'])-{''} if not x.empty else set()
    # Include other suppliers observed at any date, including after the selected period:
    # latest snapshot cannot be attributed exclusively if subsequent purchases exist.
    sets=supplier_sets(p); shared={c for c in codes if len(sets.get(c,()))>1}
    y=interval(s,a,b)
    if not y.empty: y=y.loc[~y['내부거래']&y['연결품목코드'].isin(codes)]
    tr=interval(t,a,b); hq=cfg.get('hq_warehouse','본사창고(천안)')
    if not tr.empty: tr=tr.loc[tr['연결품목코드'].isin(codes)&tr['출고창고명'].eq(hq)&tr['입고창고명'].ne(hq)]
    complete={k:k not in d['blocked'] and coverage(d['manifest'],kind,a,b) for k,kind in [('purchase','매입현황'),('sales','판매현황'),('transfer','창고이동')]}
    mon=[]
    for k,z,label,kind in [('purchase',x,'매입','매입현황'),('sales',y,'판매','판매현황')]:
        for field,unit in [('수량','수량'),('공급가액','금액')]:
            q=monthly(z,d['manifest'],kind,a,b,field=field,blocked=k in d['blocked']);q=q.rename(columns={'금액':'값'});q['구분']=label;q['단위']=unit;mon.append(q[['월','값','구분','단위','상태']])
    dates=d['stock']['기준일'].dropna() if not d['stock'].empty else pd.Series(dtype='datetime64[ns]')
    day=dates.max() if len(dates) and 'stock' not in d['blocked'] else pd.NaT
    z=d['stock'].iloc[:0].copy()
    if pd.notna(day): z=d['stock'].loc[d['stock']['기준일'].eq(day)&d['stock']['품목코드'].isin(codes)].copy()
    # Value snapshot at selected supplier's observed positive, unflagged receipt prices
    # through the snapshot date, never future receipt price nor retail price.
    ref=p.iloc[:0]
    if pd.notna(day) and not p.empty:
        ref=p.loc[p['거래일'].le(day)&p['거래처통합명'].eq(partner)&p['연결품목코드'].isin(codes)&p['수량'].gt(0)&p['공급가액'].gt(0)]
        if '원가검토' in ref: ref=ref.loc[~ref['원가검토'].fillna(True)]
    prices=pd.Series(dtype=float)
    if not ref.empty:
        g=ref.groupby('연결품목코드')[['수량','공급가액']].sum();prices=g['공급가액']/g['수량']
    if not z.empty:
        z['참고단가']=z['품목코드'].map(prices);z['참고재고금액']=z['재고수량']*z['참고단가'];z.loc[z['재고수량'].eq(0),'참고재고금액']=0.
    else: z['참고단가']=pd.Series(dtype=float);z['참고재고금액']=pd.Series(dtype=float)
    # Stock totals may explicitly hold zeros omitted from sparse warehouse rows.
    stot=d['stock_totals']; present=set(stot.loc[stot['기준일'].eq(day)&stot['합계'].notna(),'품목코드']) if pd.notna(day) and not stot.empty else set()
    stores=grouped(y,'창고명',['수량','공급가액']);warehouses=grouped(z,'창고명',['재고수량','참고재고금액']);moves=grouped(tr,'입고창고명',['수량'])
    if not z.empty:
        missing=z.loc[z['참고단가'].isna()&z['재고수량'].ne(0),'창고명'].unique();warehouses['원가 일부 미확정']=warehouses['창고명'].isin(missing)
    else: warehouses['원가 일부 미확정']=pd.Series(dtype=bool)
    master=d['master'].drop_duplicates('품목코드',keep=False).set_index('품목코드'); sku=pd.DataFrame(index=sorted(codes)); sku.index.name='품목코드'
    if len(sku):
        sku['모델']=master['모델번호'].reindex(sku.index).fillna('').replace('',np.nan).fillna(pd.Series(sku.index,index=sku.index))
        sku['상품명']=master['품목명'].reindex(sku.index).fillna('')
        for frame,field,output,key,ok in [(x,'수량','매입수량','연결품목코드',complete['purchase']),(x,'공급가액','매입금액','연결품목코드',complete['purchase']),(y,'수량','판매수량','연결품목코드',complete['sales']),(y,'공급가액','판매금액','연결품목코드',complete['sales']),(z,'재고수량','재고수량','품목코드',False),(z,'참고재고금액','참고재고금액','품목코드',False)]:
            v=frame.groupby(key)[field].sum(min_count=1) if not frame.empty else pd.Series(dtype=float);sku[output]=v.reindex(sku.index)
            if ok: sku.loc[~sku.index.isin(v.index),output]=0.
            elif key=='품목코드': sku.loc[~sku.index.isin(v.index)&sku.index.isin(present),output]=0.
        sku['복수조달']=sku.index.isin(shared)
        model=sku.groupby('모델')[['매입수량','매입금액','판매수량','판매금액','재고수량','참고재고금액']].sum(min_count=1)
        model['상품명']=sku.groupby('모델')['상품명'].first();model['복수조달']=sku.groupby('모델')['복수조달'].any();model=model.reset_index();model['품목']=model['모델']+' · '+model['상품명']
    else: model=pd.DataFrame(columns=['모델','품목','매입수량','매입금액','판매수량','판매금액','재고수량','참고재고금액','복수조달'])
    unknown=0 if z.empty else z.loc[z['참고단가'].isna(),'재고수량'].abs().sum()
    totals={'매입수량':total(x,'수량',complete['purchase']),'매입금액':total(x,'공급가액',complete['purchase']),'판매수량':total(y,'수량',complete['sales']),'판매금액':total(y,'공급가액',complete['sales']),'재고수량':total(z,'재고수량',bool(codes and codes<=present)),'참고재고금액':total(z,'참고재고금액',bool(codes and codes<=present))}
    return dict(totals=totals,monthly=pd.concat(mon,ignore_index=True),stores=stores,warehouses=warehouses,moves=moves,models=model,day=day,complete=complete,codes=len(codes),shared=len(shared),unlinked=int(x['연결품목코드'].eq('').sum()) if not x.empty else 0,missing_snapshot=len(codes-present),unknown_cost_qty=unknown,missing_values={k:int(f[['수량','공급가액']].isna().any(axis=1).sum()) if not f.empty else 0 for k,f in [('purchase',x),('sales',y)]},hq=hq)
