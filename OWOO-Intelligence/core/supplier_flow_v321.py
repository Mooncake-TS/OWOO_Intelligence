"""Supplier-centred observed product flow; not a lot ledger or stock reconciliation."""
import numpy as np
import pandas as pd
from .sales_policy import display_field, vending_codes
from .analytics import coverage, monthly, supplier_sets
from .supplier_inventory import candy_codes, quantity_filter, interval
from .flow_insights import names_for_models, paired_prices, profit_estimates, category_projection


def total(x, field, complete=True):
    if x.empty:
        return 0.0 if complete else np.nan
    return x[field].sum(min_count=1)


def grouped(x, key, fields):
    if x.empty:
        return pd.DataFrame(columns=[key, *fields])
    z = x[[key, *fields]].copy()
    z[key] = z[key].fillna('').replace('', '미분류')
    return z.groupby(key, as_index=False)[fields].sum(min_count=1)


def build_flow(d, cfg, partner, a, b, exclude_candy=True, decision=False, grouped_scope=False):
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    excluded = candy_codes(d['master']) if exclude_candy else set()

    def filtered(x):
        return quantity_filter(x, excluded) if exclude_candy else x

    p = filtered(d['purchase'])
    s = filtered(d['sales'])
    t = filtered(d['transfer'])
    sf=display_field(s)
    vc=vending_codes(d['master'])

    scope=None
    excluded_purchase_qty=excluded_purchase_amount=0.
    if grouped_scope:
        from .analysis_scope_v321 import analysis_scopes, party_key
        scopes=analysis_scopes(d['purchase'],d['master'],cfg)
        scope=scopes.get(partner,{'kind':'unknown','key':'','codes':frozenset(),'partners':[]})
        # Keep the cohort fixed across dates so opening, sales and stock do not
        # disappear merely because a SKU has no purchase within the period.
        codes=set(scope['codes'])-excluded
        x=interval(p,a,b)
        x=x.loc[x['연결품목코드'].isin(codes)].copy()
        own_purchase=x.copy()
        if scope['kind']=='supplier':
            other=interval(p,a,b)
            other=other.loc[other['거래처통합명'].map(party_key).eq(scope['key']) & other['연결품목코드'].ne('') & ~other['연결품목코드'].isin(codes)]
            excluded_purchase_qty=total(other,'수량')
            excluded_purchase_amount=total(other,'공급가액')
        sets=supplier_sets(p)
        shared={c for c in codes if len(sets.get(c,()))>1}
    else:
        x = interval(p, a, b)
        x = x.loc[x['거래처통합명'].eq(partner)] if not x.empty else x
        history = p.loc[p['거래일'].le(b)&p['거래처통합명'].eq(partner)&p['수량'].gt(0)] if not p.empty else p
        codes = (set(history['연결품목코드']) | set(x['연결품목코드'])) - {''} if not p.empty else set()
        sets = supplier_sets(p)
        shared = {c for c in codes if len(sets.get(c, ())) > 1}
        own_purchase=x.copy()
        if decision and shared:
            x=interval(p,a,b)
            x=x.loc[x['연결품목코드'].isin(codes)]

    y = interval(s, a, b)
    if not y.empty:
        y = y.loc[~y['내부거래'] & y['연결품목코드'].isin(codes)]

    tr = interval(t, a, b)
    hq = cfg.get('hq_warehouse', '본사창고(천안)')
    if not tr.empty:
        tr = tr.loc[
            tr['연결품목코드'].isin(codes)
            & tr['출고창고명'].eq(hq)
            & tr['입고창고명'].ne(hq)
        ]

    complete = {
        k: k not in d['blocked'] and coverage(d['manifest'], kind, a, b)
        for k, kind in [('purchase', '매입현황'), ('sales', '판매현황'), ('transfer', '창고이동')]
    }

    mon = []
    for k, z, label, kind in [('purchase', x, '매입', '매입현황'), ('sales', y, '판매', '판매현황')]:
        for field, unit in [('수량', '수량'), (sf if k=='sales' else '공급가액', '금액')]:
            q = monthly(z, d['manifest'], kind, a, b, field=field, blocked=k in d['blocked'])
            q = q.rename(columns={'금액': '값'})
            q['구분'] = label
            q['단위'] = unit
            mon.append(q[['월', '값', '구분', '단위', '상태']])

    stock_dates = d['stock']['기준일'].dropna() if not d['stock'].empty else pd.Series(dtype='datetime64[ns]')
    day = stock_dates.max() if len(stock_dates) and 'stock' not in d['blocked'] else pd.NaT
    start_candidates = stock_dates.loc[stock_dates.le(a)] if len(stock_dates) else stock_dates
    start_day = start_candidates.max() if len(start_candidates) and 'stock' not in d['blocked'] else pd.NaT

    z = d['stock'].iloc[:0].copy()
    opening = d['stock'].iloc[:0].copy()
    all_snapshot=d['stock'].loc[d['stock']['기준일'].eq(day)&~d['stock']['품목코드'].isin(excluded)].copy() if pd.notna(day) else d['stock'].iloc[:0].copy()
    physical=pd.DataFrame()
    if decision:
        from .decision_stock import corrected_snapshot
        all_snapshot,physical=corrected_snapshot(all_snapshot,day,hq)
        if not physical.empty:physical=physical.loc[physical['품목코드'].isin(codes)]
    if pd.notna(day):
        z=all_snapshot.loc[all_snapshot['품목코드'].isin(codes)].copy()
    if pd.notna(start_day):
        opening = d['stock'].loc[d['stock']['기준일'].eq(start_day) & d['stock']['품목코드'].isin(codes)].copy()

    stot = d['stock_totals']
    present = set(stot.loc[stot['기준일'].eq(day) & stot['합계'].notna(), '품목코드']) if pd.notna(day) and not stot.empty else set()
    present_open = set(stot.loc[stot['기준일'].eq(start_day) & stot['합계'].notna(), '품목코드']) if pd.notna(start_day) and not stot.empty else set()

    def reference_prices(cutoff):
        if pd.isna(cutoff) or p.empty:
            return pd.Series(dtype=float)
        ref = p.loc[
            p['거래일'].le(cutoff)
            & (p['거래처통합명'].eq(partner) | (decision and bool(shared)) | grouped_scope)
            & p['연결품목코드'].isin(codes)
            & p['수량'].gt(0)
            & p['공급가액'].gt(0)
        ]
        if '원가검토' in ref:
            ref = ref.loc[~ref['원가검토'].fillna(True)]
        if ref.empty:
            return pd.Series(dtype=float)
        g = ref.groupby('연결품목코드')[['수량', '공급가액']].sum()
        return g['공급가액'] / g['수량']

    def apply_prices(frame, prices):
        frame = frame.copy()
        if frame.empty:
            frame['참고단가'] = pd.Series(dtype=float)
            frame['참고재고금액'] = pd.Series(dtype=float)
            return frame
        frame['참고단가'] = frame['품목코드'].map(prices)
        frame['참고재고금액'] = frame['재고수량'] * frame['참고단가']
        frame.loc[frame['재고수량'].eq(0), '참고재고금액'] = 0.0
        return frame

    prices_now = reference_prices(day)
    prices_open = reference_prices(start_day)
    z = apply_prices(z, prices_now)
    opening = apply_prices(opening, prices_open)

    stores = grouped(y, '창고명', ['수량', sf]).rename(columns={sf:'공급가액'})
    warehouses = grouped(z, '창고명', ['재고수량', '참고재고금액'])
    opening_wh = grouped(opening, '창고명', ['재고수량', '참고재고금액'])
    moves = grouped(tr, '입고창고명', ['수량'])

    if not z.empty:
        missing = z.loc[z['참고단가'].isna() & z['재고수량'].ne(0), '창고명'].unique()
        warehouses['원가 일부 미확정'] = warehouses['창고명'].isin(missing)
    else:
        warehouses['원가 일부 미확정'] = pd.Series(dtype=bool)

    master = d['master'].drop_duplicates('품목코드', keep=False).set_index('품목코드')
    sku = pd.DataFrame(index=sorted(codes))
    sku.index.name = '품목코드'
    if len(sku):
        sku['모델'] = master['모델번호'].reindex(sku.index).fillna('').replace('', np.nan).fillna(pd.Series(sku.index, index=sku.index))
        sku['상품명'] = master['품목명'].reindex(sku.index).fillna('')
        mappings = [
            (x, '수량', '매입수량', '연결품목코드', complete['purchase']),
            (x, '공급가액', '매입금액', '연결품목코드', complete['purchase']),
            (y, '수량', '판매수량', '연결품목코드', complete['sales']),
            (y, sf, '판매금액', '연결품목코드', complete['sales']),
            (z, '재고수량', '재고수량', '품목코드', False),
            (z, '참고재고금액', '참고재고금액', '품목코드', False),
        ]
        for frame, field, output, key, ok in mappings:
            v = frame.groupby(key)[field].sum(min_count=1) if not frame.empty else pd.Series(dtype=float)
            sku[output] = v.reindex(sku.index)
            if ok:
                sku.loc[~sku.index.isin(v.index), output] = 0.0
            elif key == '품목코드':
                sku.loc[~sku.index.isin(v.index) & sku.index.isin(present), output] = 0.0
        # opening stock snapshot
        open_qty = opening.groupby('품목코드')['재고수량'].sum(min_count=1) if not opening.empty else pd.Series(dtype=float)
        open_amt = opening.groupby('품목코드')['참고재고금액'].sum(min_count=1) if not opening.empty else pd.Series(dtype=float)
        sku['기초수량'] = open_qty.reindex(sku.index)
        sku['기초재고금액'] = open_amt.reindex(sku.index)
        sku.loc[~sku.index.isin(open_qty.index) & sku.index.isin(present_open), '기초수량'] = 0.0
        sku.loc[~sku.index.isin(open_amt.index) & sku.index.isin(present_open), '기초재고금액'] = 0.0
        sku['복수조달'] = sku.index.isin(shared)
        model = sku.groupby('모델')[['기초수량', '기초재고금액', '매입수량', '매입금액', '판매수량', '판매금액', '재고수량', '참고재고금액']].sum(min_count=1)
        model['상품명'] = names_for_models(sku, master)
        model['복수조달'] = sku.groupby('모델')['복수조달'].any()
        model = model.reset_index()
        model['품목'] = model['상품명']
    else:
        model = pd.DataFrame(columns=['모델', '품목', '기초수량', '기초재고금액', '매입수량', '매입금액', '판매수량', '판매금액', '재고수량', '참고재고금액', '복수조달'])

    unknown = 0 if z.empty else z.loc[z['참고단가'].isna(), '재고수량'].abs().sum()

    opening_complete = bool(codes and codes <= present_open) if pd.notna(start_day) else False
    stock_complete = bool(codes and codes <= present)
    totals = {
        '기초수량': total(opening, '재고수량', opening_complete),
        '기초재고금액': total(opening, '참고재고금액', opening_complete),
        '매입수량': total(x, '수량', complete['purchase']),
        '매입금액': total(x, '공급가액', complete['purchase']),
        '판매수량': total(y, '수량', complete['sales']),
        '판매금액': total(y, sf, complete['sales']),
        '재고수량': total(z, '재고수량', stock_complete),
        '참고재고금액': total(z, '참고재고금액', stock_complete),
    }

    avg_purchase = np.nan
    if pd.notna(totals['매입수량']) and totals['매입수량'] and pd.notna(totals['매입금액']):
        avg_purchase = totals['매입금액'] / totals['매입수량']
    avg_sales = np.nan
    if pd.notna(totals['판매수량']) and totals['판매수량'] and pd.notna(totals['판매금액']):
        avg_sales = totals['판매금액'] / totals['판매수량']
    # Compare profit on matched SKU quantities rather than one blended price.
    historical_sales=s.loc[s['거래일'].le(day)&~s['내부거래']&s['연결품목코드'].isin(codes)] if pd.notna(day) and not s.empty else s.iloc[:0]
    profit=profit_estimates(y,z,reference_prices(b),paired_prices(historical_sales),complete['sales'])
    # Vending ERP store stock is not reliable for physical sell-through; exclude from projection only.
    forecast=category_projection(s.loc[~s['연결품목코드'].isin(vc)] if not s.empty else s,z.loc[~z['품목코드'].isin(vc)],all_snapshot.loc[~all_snapshot['품목코드'].isin(vc)],d['master'],d['manifest'],d['blocked'],day,cfg)
    guidance=pd.DataFrame()
    if decision:
        from .decision_stock import purchase_guidance
        guidance=purchase_guidance(s.loc[~s['연결품목코드'].isin(vc)],all_snapshot.loc[~all_snapshot['품목코드'].isin(vc)],d['master'],d['manifest'],d['blocked'],day,cfg,codes-vc)
    vp=y.loc[y['매출구분'].eq('자판기 간주매출')] if '매출구분' in y else y.iloc[:0]
    normal=y.loc[~y.index.isin(vp.index)]
    vend=dict(qty=total(vp,'수량'),gross=total(vp,sf),normal_gross=total(normal,sf),stock=total(z.loc[z['품목코드'].isin(vc)],'재고수량'),codes=len(codes&vc))
    return dict(
        totals=totals,
        decision_scope=bool(decision and shared and not grouped_scope), scope=scope, excluded_purchase_qty=excluded_purchase_qty, excluded_purchase_amount=excluded_purchase_amount, own_purchase_qty=total(own_purchase,'수량',complete['purchase']), own_purchase_amount=total(own_purchase,'공급가액',complete['purchase']), physical=physical, guidance=guidance, purchase_breakdown=grouped(x,'거래처통합명',['수량','공급가액']),
        averages={'평균매입단가': avg_purchase, '평균판매단가': avg_sales},
        profit=profit, forecast=forecast, vending=vend, opening_missing=len(codes-present_open),
        monthly=pd.concat(mon, ignore_index=True),
        stores=stores,
        warehouses=warehouses,
        opening_warehouses=opening_wh,
        moves=moves,
        models=model,
        day=day,
        start_day=start_day,
        complete=complete,
        codes=len(codes),
        shared=len(shared),
        unlinked=int(own_purchase['연결품목코드'].eq('').sum()) if not own_purchase.empty else 0,
        missing_snapshot=len(codes - present),
        unknown_cost_qty=unknown,
        missing_values={k: int(f[['수량', sf if k=='sales' else '공급가액']].isna().any(axis=1).sum()) if not f.empty else 0 for k, f in [('purchase', x), ('sales', y)]},
        hq=hq,
    )
