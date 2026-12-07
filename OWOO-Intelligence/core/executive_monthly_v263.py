"""Monthly observed sales for the executive category/store and declining SKU drilldown."""
import numpy as np
import pandas as pd
from .executive_flow import CODE, UNRECORDED, ok, period, total
from .executive_charts_v251 import comparison_bars


def scope(f, store=None, codes=None):
    if store is not None and '창고명' in f:
        f=f[f['창고명'].eq(store)]
    if codes is not None and CODE in f:
        f=f[f[CODE].isin(codes)]
    return f


def monthly(d,x,year,months,store=None,codes=None):
    """ERP and observed decrease adjustments in one series; no invented sales."""
    special=store is not None and UNRECORDED(store)
    s=scope(x['sales'],store,codes);p=scope(x['proxy_sales'],store,codes)
    rows=[]
    for mo in range(months[0],months[1]+1):
        r={'월':mo,'항목':f'{mo}월'}; valid=[]
        for y,label in ((year-1,'전년'),(year,'금년')):
            lo=pd.Timestamp(y,mo,1);hi=lo+pd.offsets.MonthEnd(0)
            erp=period(s,lo,hi);adj=period(p,lo,hi)
            ec=ok(d,'sales',lo,hi);ac=ok(d,'adjustment',lo,hi)
            q=total(erp,'수량') if 'sales' not in d.get('blocked',set()) and (ec or not erp.empty) else np.nan
            a=total(adj,'수량') if 'adjustment' not in d.get('blocked',set()) and (ac or not adj.empty) else np.nan
            # At unrecorded stores, months without an observed sale/adjustment are unknown, not zero.
            if special and erp.empty and adj.empty:
                v=np.nan
            elif special and adj.empty:
                v=q if not erp.empty else np.nan
            else:
                v=sum(k for k in (q,a) if pd.notna(k)) if pd.notna(q) or pd.notna(a) else np.nan
            r[label]=v
            # For regular/all-store scope, compare observed totals only for fully covered ERP months.
            # For adjustment-only stores compare only observed periods on both sides.
            valid.append(pd.notna(v) and ((ac and not adj.empty) if special else ec and pd.notna(q)))
        r['증감']=r['금년']-r['전년'] if all(valid) else np.nan
        rows.append(r)
    return pd.DataFrame(rows)


def declining(d,x,m,year,months,store=None):
    """Rank negative observed year-over-year changes for the exact store and selected category."""
    if store is not None and UNRECORDED(store):
        return pd.DataFrame(columns=['품목코드','품목명','증감'])
    vals=[]
    for y in (year-1,year):
        lo=pd.Timestamp(y,months[0],1);hi=pd.Timestamp(y,months[1],1)+pd.offsets.MonthEnd(0)
        if not ok(d,'sales',lo,hi):return pd.DataFrame(columns=['품목코드','품목명','증감'])
        s=period(scope(x['sales'],store),lo,hi);p=period(scope(x['proxy_sales'],store),lo,hi)
        if 'adjustment' in d.get('blocked',set()):p=p.iloc[:0]
        f=pd.concat([s,p],ignore_index=True)
        if f.empty:vals.append(pd.Series(dtype=float));continue
        vals.append(f.groupby(CODE)['수량'].agg(lambda q:q.sum() if q.notna().all() else np.nan))
    r=m[['품목코드','품목명']].drop_duplicates('품목코드').set_index('품목코드')
    r['전년']=vals[0].reindex(r.index,fill_value=0);r['금년']=vals[1].reindex(r.index,fill_value=0)
    r['증감']=r['금년']-r['전년']
    return r.loc[r['증감'].lt(0)].sort_values('증감').reset_index()


def render_monthly(st,d,x,m,year,months):
    st.subheader('6. 월별로 얼마나 줄어들었나?')
    names=sorted({str(v) for k in ('sales','proxy_sales','stock') for v in x[k].get('창고명',pd.Series(dtype=str)).dropna().unique() if str(v).strip()})
    opts=['전체']+names
    default=st.session_state.get('exec_v26_store','전체')
    pick=st.selectbox('월별 분석 매장',opts,index=opts.index(default) if default in opts else 0,key='exec_v263_month_store')
    store=None if pick=='전체' else pick
    z=monthly(d,x,year,months,store)
    st.markdown(f'**{pick} | 선택 분류 전체 판매수량**')
    st.plotly_chart(comparison_bars(z,year),width='stretch',theme=None,key='exec_v263_month_all',config={'displayModeBar':False})
    if z['증감'].notna().all():st.markdown(f'**기간 누적 증감: {z["증감"].sum():+,.0f}개**')
    # Concise, essential comparison qualification only. No grey captions.
    if store is None:st.markdown('**비교 기준:** ERP 판매 + 확인된 조정판매 (전년 조정자료 미등록 시 확인분 비교)')
    elif UNRECORDED(store):st.markdown('**조정월 기준 판매수량 · 비교자료 없는 월은 —**')
    r=declining(d,x,m,year,months,store)
    st.markdown('**판매 감소 품목 월별 분석**')
    if r.empty:
        st.info('비교 가능한 감소 품목이 없습니다.');return
    mode=st.radio('감소 품목 범위',['감소 TOP 5','감소 TOP 10','감소 TOP 20','직접 선택'],horizontal=True,key='exec_v263_month_mode')
    labels={row['품목코드']:f"{row['품목명']} | {row['품목코드']} ({row['증감']:+,.0f}개)" for _,row in r.iterrows()}
    if mode=='직접 선택':
        codes=st.multiselect('감소 품목 선택 (복수 가능)',list(labels),format_func=lambda c:labels[c],key='exec_v263_month_codes_'+str(pick),default=[])
    else:codes=r.head(int(mode.split()[-1]))['품목코드'].tolist()
    if not codes:return
    st.markdown(f'**선택 감소 품목 {len(codes)}종 | {pick}**')
    if mode!='직접 선택':
        with st.expander('선택된 감소 품목'):
            for c in codes:st.write(labels[c])
    q=monthly(d,x,year,months,store,set(codes))
    st.plotly_chart(comparison_bars(q,year),width='stretch',theme=None,key='exec_v263_month_sku',config={'displayModeBar':False})
    if q['증감'].notna().all():st.markdown(f'**선택 품목 누적 증감: {q["증감"].sum():+,.0f}개**')
