"""Compact executive report. Only one optional detailed table is rendered."""
import pandas as pd
import numpy as np
import streamlit as st
import plotly.graph_objects as go
from .executive_flow import (prices,selected,yearly,comparison,rankings,period,routes,snapshot,total,ok,UNRECORDED,report_sales,flow_balance)
from .product_flow_view import render_product_flow
from .executive_flow_charts import render_warehouse_and_monthly


def fmt(v,money=False):
    return '미확인' if pd.isna(v) else f'{v:,.0f}'+('원' if money else '개')


def table(x,key):
    x=x.drop(columns=[c for c in x if '누락행' in c or '반품' in c],errors='ignore')
    st.dataframe(x,hide_index=True,width='stretch',column_config={c:st.column_config.NumberColumn(format='%.1f%%' if '(%)' in c else 'localized') for c in x.select_dtypes(include='number').columns if c!='월'})
    st.download_button('CSV 다운로드',x.to_csv(index=False).encode('utf-8-sig'),key+'.csv',key='exec_'+key)


def flow(a,y,mo,partial=()):
    fig=go.Figure();fig.update_xaxes(visible=False,range=[0,1]);fig.update_yaxes(visible=False,range=[0,1]);fig.update_layout(template='plotly_white',height=500,margin=dict(l=8,r=8,t=8,b=8),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)')
    def box(x,z,w,h,title,lines,fill='#F0F4F9',fg='#24354B'):
        fig.add_shape(type='rect',x0=x-w/2,x1=x+w/2,y0=z-h/2,y1=z+h/2,fillcolor=fill,line=dict(color='#CBD5E1',width=1))
        fig.add_annotation(x=x,y=z,text='<b>'+title+'</b><br>'+ '<br>'.join(lines),showarrow=False,font=dict(size=13,color=fg),align='center')
    def arrow(x,y,x2,y2):fig.add_annotation(x=x2,y=y2,ax=x,ay=y,axref='x',ayref='y',xref='x',yref='y',showarrow=True,arrowhead=2,arrowsize=.9,arrowcolor='#94A3B8',text='')
    f=lambda k:fmt(a[k]);m=lambda k:fmt(a[k],True)
    box(.24,.88,.43,.19,'연초 기초재고',[f('기초재고'),m('기초 참고원가')]);box(.76,.88,.43,.19,'당기 매입',[f('매입'),m('실제 매입액')]);arrow(.24,.785,.43,.69);arrow(.76,.785,.57,.69)
    box(.5,.59,.55,.19,'판매가능상품',[f('판매가능수량'),m('판매가능원가(참고)')],'#2563EB','#FFFFFF');arrow(.4,.495,.23,.365);arrow(.6,.495,.77,.365)
    box(.23,.27,.43,.21,'판매수량 (확인분)' if partial else '판매수량 (조정 포함)',[f('판매(조정포함)'),'ERP 매출 '+m('ERP 매출액')],'#ECFDF5','#0F766E');box(.77,.27,.43,.21,f'{mo}월 말 전산재고',[f('기말재고'),m('기말 참고원가')]);
    fig.add_annotation(x=.5,y=.075,showarrow=False,text='조정판매 '+f('조정판매')+' · 기타 재고조정 '+f('조정(판매제외)')+'<br>자가사용 '+f('자가사용')+' · 폐기 '+f('폐기')+' · 기준일 차이 별도 검증',font=dict(size=11,color='#64748B'))
    st.plotly_chart(fig,width='stretch',theme=None,key='exec_flow')
    gap,residual=flow_balance(a)
    signed=lambda v: '산출 불가' if pd.isna(v) else f'{v:+,.0f}개' if v else '0개'
    note=' (확인된 판매분 기준 · 잠정)' if partial else ''
    st.caption(f'수량 차이{note}: 판매가능수량 − 판매수량 − {mo}월 말 전산재고 = {signed(gap)} · 일반 재고조정·자가사용·폐기 반영 후 = {signed(residual)}')
    if partial:st.caption('판매 자료 일부 미확인: '+', '.join(partial)+' · 확인 가능한 수량만 표시하며 전년 비교 기준은 변경하지 않습니다.')
    c=st.columns(3);c[0].metric('본사 → 매장 공급(순량)',f('본사→매장'));c[0].caption(m('본사→매장 참고원가')+' 참고원가');c[1].metric('본사 잔량',f('본사 기말'));c[2].metric('본사 외 잔량',f('매장 기말'))
    st.caption('창고이동은 내부 물류이며 판매나 전사 재고 차감으로 중복 처리하지 않습니다.')


def aggregate_stores(sc):
    if sc.empty:return sc
    nums=[c for c in sc if c.startswith(('전년 ','금년 ')) and pd.api.types.is_numeric_dtype(sc[c]) and '누락행' not in c]
    # Only count observed adjustment events for the special stores. Normal store totals require every selected month.
    g=sc.groupby('매장')[nums].agg(lambda s:s.sum(min_count=len(s))).reset_index()
    for p in ('전년 ','금년 '):
        key=p+'판매(조정포함)';special=g['매장'].map(UNRECORDED)
        g.loc[special,key]=g.loc[special,'매장'].map(sc.groupby('매장')[key].sum(min_count=1))
    for k in ('본사공급','ERP 판매','ERP 매출액','판매(조정포함)'):
        g[k+' 증감']=g['금년 '+k]-g['전년 '+k];g[k+' 증감률(%)']=(g['금년 '+k]/g['전년 '+k].where(g['전년 '+k].gt(0))-1)*100
    g['상태']=g['매장'].map(lambda w:'조정일 기준 추정 · 실제 판매월 미상' if UNRECORDED(w) else 'ERP 조회 기준')
    return g


def render_executive(d,cfg,year,months):
    st.caption('연초 재고 → 매입 → 매장 배분 → 판매 → 잔여재고')
    if st.radio('화면',['임원 보고','기존 ERP 수불 상세 (조정판매 재분류 전)'],horizontal=True,key='exec_mode_v22')!='임원 보고':
        render_product_flow(d,cfg,year,months);return
    m=d['master'];cats=sorted(v for v in m['대분류'].dropna().unique() if v)
    if not cats:st.warning('상품마스터에 분류가 없습니다.');return
    c=st.columns(3);cat=c[0].selectbox('대분류',cats,index=cats.index('방수팩') if '방수팩' in cats else 0,key='exec_cat');m=m[m['대분류'].eq(cat)]
    sub=c[1].multiselect('소분류 (전체 가능)',sorted(v for v in m['소분류'].dropna().unique() if v),key='exec_sub_'+cat)
    if sub:m=m[m['소분류'].isin(sub)]
    models=c[2].multiselect('모델 (전체 가능)',sorted(v for v in m['모델번호'].dropna().unique() if v),key='exec_model_'+cat)
    if models:m=m[m['모델번호'].isin(models)]
    labels=dict(zip(m['품목코드'],m['품목명']));sku=st.multiselect('품목코드 (미선택: 전체)',sorted(labels),format_func=lambda s:f'{labels[s]} | {s}',key='exec_sku_'+cat)
    if sku:m=m[m['품목코드'].isin(sku)]
    if m.empty:st.info('선택한 상품이 없습니다.');return
    with st.expander('원가 평가 설정'):
        vat=st.radio('마스터 입고단가 평가 기준',['VAT 제외 단가로 가정 (+10%)','VAT 포함 단가로 가정 (그대로)'],horizontal=True,key='exec_vat')
    ref=prices(m,1.1 if vat.startswith('VAT 제외') else 1);x=selected(d,set(m['품목코드']),ref);hq=cfg['hq_warehouse'];a,b=months
    st.caption(f'{len(m):,}개 품목 · 종합 흐름 1~{b}월 / 상세 {a}~{b}월 · ERP 합계(VAT 포함), 매입액 미기재 제외, 수량 유지. 재고 원가는 최신 마스터 기준 참고 평가이며 FIFO 확정원가가 아닙니다.')
    cur=yearly(d,x,year,b,hq);prev=yearly(d,x,year-1,b,hq)
    sales_report,partial=report_sales(d,x,year,b,cur)
    st.subheader('종합 수불 흐름');flow({**cur,**sales_report},year,b,partial)
    c=st.columns(3);delta=cur['ERP 판매']-prev['ERP 판매'];rate=(cur['ERP 판매']/prev['ERP 판매']-1)*100 if prev['ERP 판매']>0 else np.nan
    c[0].metric('전년 ERP 판매',fmt(prev['ERP 판매']));c[1].metric('금년 ERP 판매',fmt(cur['ERP 판매']),delta=None if pd.isna(rate) else f'{delta:+,.0f}개 ({rate:+.1f}%)');c[2].metric('금년 조정판매',fmt(cur['조정판매']))
    st.caption('소노캄·웰리힐리는 재고조정 감소분만 판매 추정으로 반영합니다. 증가 조정은 기타 재고조정에 남깁니다. 실제 판매월·매출액은 미확인입니다. 전년 조정자료가 없는 경우 ERP 판매끼리만 비교합니다.')
    lo=pd.Timestamp(year,a,1);hi=pd.Timestamp(year,b,1)+pd.offsets.MonthEnd(0)
    adj=period(x['adjustment'],pd.Timestamp(year,1,1),hi);proxy=period(x['proxy_sales'],pd.Timestamp(year,1,1),hi)
    if not adj.empty:
        special=adj[adj['창고명'].map(UNRECORDED)]
        if not special.empty:
            lines=[]
            for w,z in special.groupby('창고명'):
                v=proxy[proxy['창고명'].eq(w)] if not proxy.empty else proxy
                dates=', '.join(z['거래일'].dt.strftime('%m/%d').drop_duplicates().sort_values());lines.append(f'{w} {dates}: {fmt(total(v,"수량"))}')
            st.caption('조정 기록: '+' · '.join(lines)+' (조정일 기준, 이후 판매 미확인)')
    render_warehouse_and_monthly(st,d,x,year,b,hq,{**cur,**sales_report})
    # Only one optional detail surface remains.
    st.subheader('상세 분석')
    mode=st.selectbox('확인할 자료',['선택 안 함','월별 전년 비교','매장별 배분·판매','매장별 월별 비교','품목별 순위','재고조정 상세','입고 상세','창고이동 상세','ERP 판매 상세','현재고 상세','종합 비교'],key='exec_detail_v22')
    if mode=='월별 전년 비교':
        z=comparison(d,x,year,months,hq)
        cols=['월']+ [p+k for k in ['매입','매입액','본사공급','ERP 판매','ERP 매출액','조정판매','판매(조정포함)','기타 재고조정'] for p in ('전년 ','금년 ')]+['ERP 판매 증감률(%)']
        table(z[[k for k in cols if k in z]],'monthly_comparison')
    elif mode in ('매장별 배분·판매','매장별 월별 비교'):
        sc=comparison(d,x,year,months,hq,True)
        if sc.empty:st.info('매장 기록 없음')
        else:
            if mode=='매장별 배분·판매':
                g=aggregate_stores(sc);end=snapshot(d,x['stock'],hi)
                g['금년 기말재고']=np.nan if end is None else g['매장'].map(end.groupby('창고명')['재고수량'].sum() if not end.empty else pd.Series(dtype=float)).fillna(0)
                cols=['매장','전년 본사공급','금년 본사공급','전년 ERP 판매','금년 ERP 판매','ERP 판매 증감률(%)','금년 조정판매','금년 판매(조정포함)','금년 기말재고','상태'];table(g[cols].sort_values('금년 판매(조정포함)',ascending=False),'store_summary')
            else:
                w=st.selectbox('매장',sorted(sc['매장'].unique()),key='exec_store_month_v22');z=sc[sc['매장'].eq(w)];cols=['월','전년 본사공급','금년 본사공급','전년 ERP 판매','금년 ERP 판매','ERP 판매 증감률(%)','금년 조정판매','금년 판매(조정포함)','금년 기타 재고조정','판매 상태'];table(z[cols],'store_months')
    elif mode=='품목별 순위':
        names=sorted(set(v for f in x.values() if '창고명' in f for v in f['창고명'].dropna().unique() if v))
        store=st.selectbox('매장',['전체']+names,key='exec_rank_store_v22');rank=rankings(d,x,m,year,months,hq,None if store=='전체' else store)
        level=st.radio('집계 단위',['개별 품목코드','모델번호','소분류'],horizontal=True,key='exec_rank_level')
        if level!='개별 품목코드':
            numeric=[k for k in rank.select_dtypes(include='number').columns if '(%)' not in k];rank=rank.assign(**{level:rank[level].fillna('미분류').replace('', '미분류')}).groupby(level,as_index=False)[numeric].sum(min_count=1);rank['품목명']=rank[level]
        opts=['매입','매입액','본사공급','금년 판매(조정포함)','금년 판매','금년 매출액','기말재고','기말 참고원가','판매 증감'];c=st.columns(3);metric=c[0].selectbox('순위 기준',opts,index=3,key='exec_rank_metric_v22');ascending=c[1].radio('정렬',['상위','하위'],horizontal=True,key='exec_rank_dir')=='하위';n=c[2].selectbox('표시 개수',[10,20,30,50],key='exec_rank_n')
        cols=list(dict.fromkeys(['품목명',level if level!='개별 품목코드' else '품목코드',metric,'전년 판매','금년 판매','금년 조정판매','금년 판매(조정포함)','기말재고']));table(rank.dropna(subset=[metric]).sort_values(metric,ascending=ascending).head(n)[cols],'sku_ranking')
    elif mode=='종합 비교':
        keys=['기초재고','기초 참고원가','매입','실제 매입액','판매가능수량','판매가능원가(참고)','본사→매장','ERP 판매','ERP 매출액','조정판매','판매(조정포함)','조정(판매제외)','조정','자가사용','폐기','기말재고','기말 참고원가'];table(pd.DataFrame([{'항목':k,str(year-1):prev[k],str(year):cur[k],'증감':cur[k]-prev[k]} for k in keys]),'annual_comparison')
    elif mode=='현재고 상세':
        z=snapshot(d,x['stock'],hi)
        if z is None:st.info('해당 기준일 재고 스냅샷 없음')
        else:table(z[[k for k in ['기준일','창고명','연결품목코드','품목명','재고수량','참고원가'] if k in z]],'stock_detail')
    elif mode!='선택 안 함':
        key={'재고조정 상세':'adjustment','입고 상세':'purchase','창고이동 상세':'transfer','ERP 판매 상세':'sales'}[mode];z=period(x[key],lo,hi).copy()
        if key=='adjustment' and not z.empty:z['처리 구분']=np.where(z['창고명'].map(UNRECORDED)&z['수량'].lt(0),'조정판매','기타 재고조정')
        cols=['거래일','거래처명','창고명','출고창고명','입고창고명','연결품목코드','품목명','장부수량','실사수량','수량','ERP금액','금액(수량*입고단가)','처리 구분','적요'];table(z[[k for k in cols if k in z]],'detail_'+key)
    with st.expander('종합 분석 의견'):
        memo=st.text_area('분석 의견',height=170,key=f'exec_memo_{year}_{cat}_{a}_{b}');st.download_button('분석 의견 TXT 저장',memo.encode('utf-8-sig'),f'{cat}_{year}_분석의견.txt',key='exec_memo_save')
