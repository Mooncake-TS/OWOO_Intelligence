"""THEME product movement and year-over-year analysis; ERP only for quantities."""
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
from .analytics import coverage
from .loader import FOLDERS

UNRECORDED = {'웰리힐리','소노캄경주','소노캄 경주'}
def is_unrecorded(s):return '웰리힐리' in str(s) or '소노캄' in str(s)

def show_table(x,key):
    st.dataframe(x,hide_index=True,width='stretch')
    st.download_button('CSV 다운로드',x.to_csv(index=False).encode('utf-8-sig'),key+'.csv',key=key)

def render_product_flow(d,cfg,year,months):
    st.subheader('상품별 입출고 · 판매 · 전년 대비')
    st.caption('상품마스터 기준 · ERP 판매 실적과 재고조정 구분 · 매입은 내부 조달 포함 · 금액은 VAT 포함')
    m=d['master'];raw=d.get('erp_sales',d['sales']); a,b=months
    if m.empty or raw.empty or d['purchase'].empty:
        st.error('상품마스터·판매·매입 자료 확인 필요');return
    cols=st.columns(3)
    cats=sorted(x for x in m['대분류'].unique() if x)
    default=[x for x in ['방수팩','모자'] if x in cats]
    chosen=cols[0].multiselect('대분류',cats,default=default or cats[:1],key='flow_categories')
    m=m[m['대분류'].isin(chosen)]
    subs=sorted(x for x in m['소분류'].unique() if x)
    sub=cols[1].multiselect('소분류 (미선택: 전체)',subs,key='flow_sub')
    if sub:m=m[m['소분류'].isin(sub)]
    models=sorted(x for x in m['모델번호'].unique() if x)
    model=cols[2].multiselect('모델번호 (미선택: 전체)',models,key='flow_model')
    if model:m=m[m['모델번호'].isin(model)]
    if m.empty:st.info('상품군을 선택하세요.');return
    codes=m['품목코드'].unique().tolist(); labels=dict(zip(m['품목코드'],m['품목명']))
    sku=st.multiselect('품목코드 (미선택: 전체)',sorted(codes),format_func=lambda x:f'{labels.get(x,x)} | {x}',key='flow_sku')
    codes=set(sku or codes)
    def selected(x):return x[x['연결품목코드'].isin(codes)].copy() if not x.empty and '연결품목코드' in x else pd.DataFrame()
    all_frames={k:selected(d.get(k,pd.DataFrame())) for k in ['purchase','transfer','adjustment','self_use','disposal','stock']};all_frames['sales']=selected(raw)
    start=pd.Timestamp(year,a,1);end=pd.Timestamp(year,b,1)+pd.offsets.MonthEnd(0)
    prior_start=start-pd.DateOffset(years=1);prior_end=pd.Timestamp(year-1,b,1)+pd.offsets.MonthEnd(0)
    def period(x,lo=start,hi=end):return x[x['거래일'].between(lo,hi)].copy() if '거래일' in x else x
    wh=sorted(set(v for k,x in all_frames.items() for c in ['창고명','출고창고명','입고창고명'] if c in x for v in x[c].dropna().unique() if v))
    store=st.selectbox('매장 상세 (전체: 전사)', ['전체']+wh,key='flow_store')
    s=all_frames['sales']; t=all_frames['transfer'];adj=all_frames['adjustment'];stock=all_frames['stock']
    sp=s if store=='전체' or s.empty else s[s['창고명'].eq(store)]
    tp=t if store=='전체' or t.empty else t[t['출고창고명'].eq(store)|t['입고창고명'].eq(store)]
    ap=adj if store=='전체' or adj.empty else adj[adj['창고명'].eq(store)]
    p=all_frames['purchase'] if store in ['전체',cfg['hq_warehouse']] else pd.DataFrame()
    def sumq(x,field='수량'):return x[field].sum(min_count=1) if not x.empty and field in x else 0
    def covered(k,lo,hi):return k not in d['blocked'] and coverage(d['manifest'],FOLDERS[k],lo,hi)
    def fmt(v):return '미집계' if pd.isna(v) else f'{v:,.0f}개'
    no_sales=store!='전체' and is_unrecorded(store)
    cs=period(sp);ct=period(tp);ca=period(ap);cp=period(p)
    def complete_value(x,k,lo,hi):return sumq(period(x,lo,hi)) if covered(k,lo,hi) else np.nan
    snap=stock[stock['기준일'].le(end)] if not stock.empty else stock
    day=snap['기준일'].max() if not snap.empty else pd.NaT
    current=snap[snap['기준일'].eq(day)] if not snap.empty else snap
    if store!='전체' and not current.empty:current=current[current['창고명'].eq(store)]
    c=st.columns(5)
    c[0].metric('매입(본사)' if store in ['전체',cfg['hq_warehouse']] else '직접 매입 범위 외',fmt(complete_value(p,'purchase',start,end)) if store in ['전체',cfg['hq_warehouse']] else '—')
    c[1].metric('이동 순수량(경로합계)',fmt(complete_value(tp,'transfer',start,end)))
    c[2].metric('ERP 판매',fmt(np.nan if no_sales else complete_value(sp,'sales',start,end)))
    c[3].metric('재고조정 순수량',fmt(complete_value(ap,'adjustment',start,end)))
    c[4].metric(f'전산재고 {day:%m/%d}' if pd.notna(day) else '전산재고 없음',fmt(sumq(current,'재고수량')) if pd.notna(day) else '—')
    st.caption('창고이동은 내부 이동이며 전사 판매나 재고 차감으로 중복 반영하지 않습니다. 웰리힐리·소노캄의 판매수량은 미집계입니다. 재고조정은 판매량으로 환산하지 않습니다.')
    summary=[]
    for month in range(a,b+1):
        lo=pd.Timestamp(year,month,1);hi=lo+pd.offsets.MonthEnd(0)
        tr=period(tp,lo,hi)
        row={'월':f'{month:02d}월','매입':complete_value(p,'purchase',lo,hi) if store in ['전체',cfg['hq_warehouse']] else np.nan,
             '이동 경로 순수량':complete_value(tp,'transfer',lo,hi),'ERP 판매':np.nan if no_sales else complete_value(sp,'sales',lo,hi),'재고조정':complete_value(ap,'adjustment',lo,hi)}
        if store!='전체' and covered('transfer',lo,hi):
            row['이동입고']=sumq(tr[tr['입고창고명'].eq(store)]) if not tr.empty else 0;row['이동출고']=sumq(tr[tr['출고창고명'].eq(store)]) if not tr.empty else 0
        summary.append(row)
    z=pd.DataFrame(summary);st.markdown('#### 월별 매입·이동·판매·조정');st.plotly_chart(px.bar(z,x='월',y=['매입','이동 경로 순수량','ERP 판매','재고조정'],barmode='group'),width='stretch');show_table(z,'flow_monthly')
    st.markdown('#### 매장별·월별 전년 대비 ERP 판매')
    compare=[]
    store_names=wh if store=='전체' else [store]
    for mo in range(a,b+1):
        for w in store_names:
            r={'매장':w,'월':mo}; vals=[]; amounts=[]
            for y in [year-1,year]:
                lo=pd.Timestamp(y,mo,1);hi=lo+pd.offsets.MonthEnd(0)
                x=period(s,lo,hi);x=x[x['창고명'].eq(w)] if not x.empty else x
                ok=covered('sales',lo,hi) and not is_unrecorded(w)
                vals.append(sumq(x) if ok else np.nan);amounts.append(sumq(x,'합계') if ok else np.nan)
            r.update({'전년 수량':vals[0],'금년 수량':vals[1],'증감수량':vals[1]-vals[0],'증감률(%)':(vals[1]/vals[0]-1)*100 if vals[0]>0 else np.nan,'전년 금액':amounts[0],'금년 금액':amounts[1],'금액 증감률(%)':(amounts[1]/amounts[0]-1)*100 if amounts[0]>0 else np.nan,'비교상태':'판매 미집계' if is_unrecorded(w) else '전년 실적 없음/비교 불가' if pd.isna(vals[0]) or vals[0]<=0 else '조회 자료 기준'})
            compare.append(r)
    cmp=pd.DataFrame(compare)
    if not cmp.empty:
        obs=cmp[~cmp['매장'].map(is_unrecorded)]; agg=obs.groupby('월',as_index=False)[['전년 수량','금년 수량']].sum(min_count=1)
        st.plotly_chart(px.bar(agg,x='월',y=['전년 수량','금년 수량'],barmode='group'),width='stretch')
        totals=obs.groupby('매장',as_index=False)[['전년 수량','금년 수량','전년 금액','금년 금액']].sum(min_count=1);totals['증감수량']=totals['금년 수량']-totals['전년 수량'];totals['증감률(%)']=(totals['금년 수량']/totals['전년 수량'].where(totals['전년 수량']>0)-1)*100
        show_table(totals,'flow_store_total');show_table(cmp,'flow_store_yoy')
    st.caption('매장 합계는 확보 월의 관측값 합계입니다. 조회 기간이 확인되지 않거나 전년 판매량이 0인 경우 증감률은 표시하지 않습니다. 전년 조회 완전성·매장 영업기간은 별도 확인이 필요합니다.')
    with st.expander('월별 창고이동 경로 합계'):
        if not ct.empty:
            route=ct.assign(월=ct['거래일'].dt.strftime('%Y-%m')).groupby(['월','출고창고명','입고창고명'],as_index=False)['수량'].sum(min_count=1)
            show_table(route,'flow_routes')
        else:st.info('해당 기간 이동 내역 없음 또는 자료 미등록')
    with st.expander('전산재고 창고별 합계'):
        if not current.empty:
            show_table(current.groupby('창고명',as_index=False)['재고수량'].sum(min_count=1).sort_values('재고수량',ascending=False),'flow_stock_summary')
    for title,x,key,columns in [('입고 일자별',cp,'flow_purchase',['거래일','거래처명','연결품목코드','품목명','수량','합계']),('창고이동 일자별',ct,'flow_transfer',['거래일','출고창고명','입고창고명','연결품목코드','품목명','수량']),('판매 일자별',cs,'flow_sales',['거래일','창고명','연결품목코드','품목명','수량','합계']),('재고조정 일자별',ca,'flow_adjustment',['거래일','창고명','연결품목코드','품목명','장부수량','실사수량','수량','적요']),('전산재고 상세',current,'flow_stock',['기준일','창고명','품목코드','품목명','재고수량'])]:
        with st.expander(title):
            if x.empty:st.info('조회 조건에 해당하는 기록 없음 또는 원본 미등록')
            else:show_table(x[[v for v in columns if v in x]],key)
    st.markdown('#### 전사 수불 검증 (실제 스냅샷 간)')
    if store!='전체':st.info('폐기 원본에는 창고명이 없어 전사 수불 검증만 제공합니다.');return
    if stock.empty or pd.isna(day):st.info('재고 원본 없음');return
    previous=stock[stock['기준일'].le(start)]['기준일'].max()
    if pd.isna(previous) or previous>=day:st.info('비교 가능한 기초·기말 스냅샷 없음');return
    lo=previous+pd.Timedelta(days=1);hi=day
    kinds=['purchase','sales','self_use','disposal','adjustment']
    if not all(covered(k,lo,hi) for k in kinds):st.warning('스냅샷 간 재고조정 또는 거래 조회기간 미확정: 잠정 대사입니다.')
    def by(x,c='수량'):return x.groupby('연결품목코드')[c].sum() if not x.empty else pd.Series(dtype=float)
    parts={'기초재고':by(stock[stock['기준일'].eq(previous)],'재고수량'),'기말재고':by(stock[stock['기준일'].eq(day)],'재고수량')}
    for k,l in zip(kinds,['매입','ERP 판매','자가사용','폐기','재고조정']):parts[l]=by(period(all_frames[k],lo,hi))
    rec=pd.DataFrame(parts).reindex(sorted(codes)).fillna(0);rec['계산재고']=rec['기초재고']+rec['매입']-rec['ERP 판매']-rec['자가사용']-rec['폐기']+rec['재고조정'];rec['미설명 차이']=rec['기말재고']-rec['계산재고'];rec.index.name='품목코드';rec=rec.reset_index();rec.insert(1,'품목명',rec['품목코드'].map(labels))
    st.caption(f'{previous:%Y-%m-%d} 스냅샷 당일 거래 제외 가정 → {day:%Y-%m-%d} 스냅샷. 조회 시각 미확정; 오레브 11/30 등 시점 차이를 자동 상쇄하지 않습니다.')
    show_table(rec,'flow_reconcile')
