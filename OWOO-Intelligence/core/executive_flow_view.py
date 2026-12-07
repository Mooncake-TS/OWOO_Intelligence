"""Board-facing screen: all calculations are derived from the shared ERP data."""
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from .executive_flow import (prices,selected,yearly,comparison,rankings,period,routes,snapshot,total,ok,UNRECORDED)
from .product_flow_view import render_product_flow


def fmt(v,money=False):
    return '미확인' if pd.isna(v) else f'{v:,.0f}'+('원' if money else '개')

def table(x,key):
    st.dataframe(x,hide_index=True,width='stretch',column_config={c:st.column_config.NumberColumn(format='%.1f%%' if '(%)' in c else 'localized') for c in x.select_dtypes(include='number').columns if c!='월'})
    st.download_button('CSV 다운로드',x.to_csv(index=False).encode('utf-8-sig'),key+'.csv',key='exec_'+key)

def flow(a,y,mo):
    # Two lanes: company balance and warehouse distribution. Transfers are NOT deductions.
    fig=go.Figure();fig.update_xaxes(visible=False,range=[0,1]);fig.update_yaxes(visible=False,range=[0,1]);fig.update_layout(height=470,margin=dict(l=5,r=5,t=8,b=8),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)')
    def box(x,z,w,h,title,lines,fill='#E7EFF9',fg='#173C62'):
        fig.add_shape(type='rect',x0=x-w/2,x1=x+w/2,y0=z-h/2,y1=z+h/2,fillcolor=fill,line=dict(color='#A9BDCF',width=1))
        fig.add_annotation(x=x,y=z,text='<b>'+title+'</b><br>'+ '<br>'.join(lines),showarrow=False,font=dict(size=12,color=fg),align='center')
    def arrow(x,y,x2,y2):fig.add_annotation(x=x2,y=y2,ax=x,ay=y,axref='x',ayref='y',xref='x',yref='y',showarrow=True,arrowhead=2,arrowsize=.9,arrowcolor='#8499AB',text='')
    f=lambda k:fmt(a[k]);m=lambda k:fmt(a[k],True)
    box(.24,.88,.43,.19,'연초 기초재고',[f('기초재고'),m('기초 참고원가')]);box(.76,.88,.43,.19,'당기 매입',[f('매입'),m('실제 매입액')]);arrow(.24,.785,.43,.69);arrow(.76,.785,.57,.69)
    box(.5,.59,.55,.19,'판매가능상품',[f('판매가능수량'),m('판매가능원가(참고)')],'#245B8C','#FFFFFF');arrow(.4,.495,.23,.365);arrow(.6,.495,.77,.365)
    box(.23,.27,.43,.19,'ERP 판매',[f('ERP 판매'),m('ERP 매출액')],'#E1F0E8','#225C42');box(.77,.27,.43,.19,f'{mo}월 말 전산재고',[f('기말재고'),m('기말 참고원가')]);
    fig.add_annotation(x=.5,y=.075,showarrow=False,text='재고조정 '+f('조정')+' · 자가사용 '+f('자가사용')+' · 폐기 '+f('폐기')+'<br>기준일/범위/미집계에 따른 차이 별도 확인',font=dict(size=11,color='#71849A'))
    st.plotly_chart(fig,width='stretch',key='exec_flow')
    st.markdown('**물류 흐름 (판매·재고 차감과 별개)**')
    c=st.columns(3);c[0].metric('본사 → 매장 공급(순량)',f('본사→매장'));c[0].caption(m('본사→매장 참고원가')+' 참고원가');c[1].metric('매장 → 본사 반품(순량)',f('매장→본사'));c[2].metric('기타 창고 간 이동(순량)',f('매장간 이동'));st.caption('본사 이외의 창고를 매장으로 표시합니다. 부서창고 포함 여부는 별도 확인이 필요합니다.')
    c=st.columns(2);c[0].metric('본사 잔량',f('본사 기말'));c[1].metric('본사 외 잔량',f('매장 기말'))

def render_executive(d,cfg,year,months):
    st.caption('임원 보고용 | 연초 재고 → 매입 → 매장 배분 → 판매 → 잔여재고 · ERP 원본 기준')
    if st.radio('화면', ['임원 보고용 요약·분석','기존 상품별 수불 상세'],horizontal=True,key='exec_mode')=='기존 상품별 수불 상세':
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
    vat=st.radio('마스터 입고단가 평가 기준',['VAT 제외 단가로 가정 (+10%)','VAT 포함 단가로 가정 (그대로)'],horizontal=True,key='exec_vat')
    ref=prices(m,1.1 if vat.startswith('VAT 제외') else 1);x=selected(d,set(m['품목코드']),ref);hq=cfg['hq_warehouse'];a,b=months
    st.caption(f'{len(m):,}개 품목코드 · 연간 흐름은 1~{b}월, 월별/순위/매장 상세는 {a}~{b}월 · VAT 포함 보고 기준. 기초·기말·이동 원가는 최신 마스터 입고단가 참고 평가(역사적 FIFO 원가 아님). 실제 매입액은 ERP 합계. 금액·단가 누락 행은 제외한 확인분 합계이며, 누락 건수는 별도 표시합니다. 완전한 원가가 아닙니다.')
    st.warning('웰리힐리·소노캄은 판매수량 ERP 미집계이며 재고조정으로 감소 처리됩니다. 전사 ERP 판매는 기록된 수량만 포함합니다. 재고조정은 판매로 간주하지 않습니다. 2025년 조회 완전성·영업기간 및 창고 범위 확인 필요.')
    cur=yearly(d,x,year,b,hq);prev=yearly(d,x,year-1,b,hq)
    st.header('01. 연초부터의 종합 흐름');flow(cur,year,b)
    incomplete={k:int(v) for k,v in cur.items() if k.endswith('누락행') and pd.notna(v) and v>0}
    if incomplete:st.warning('금액/원가 확인분 합계(잠정): '+ ' · '.join(f'{k} {v:,}건' for k,v in incomplete.items())+' — 전체 원가 확정 전 보완 필요.')
    rows=[]
    for k in cur:
        p,v=prev[k],cur[k];rows.append({'항목':k,str(year-1):p,str(year):v,'증감':v-p,'증감률(%)':(v/p-1)*100 if p>0 and not k.endswith('(%)') else np.nan})
    with st.expander('전년 동기간 종합 비교',expanded=True):table(pd.DataFrame(rows),'annual_comparison');st.caption('기말 기준일의 재고 원본이 없으면 미확인(가까운 날짜로 대체하지 않음). 판매율 차이는 %p.')
    st.header('02. 월별 전년 대비 매입 · 배분 · 판매')
    monthly=comparison(d,x,year,months,hq)
    measure=st.radio('그래프 기준',['수량','금액'],horizontal=True,key='exec_month_measure')
    for title,key in [('매입','매입' if measure=='수량' else '매입액'),('본사 공급','본사공급' if measure=='수량' else '공급 참고원가'),('ERP 판매','ERP 판매' if measure=='수량' else 'ERP 매출액')]:
        st.markdown('#### '+title)
        p,c='전년 '+key,'금년 '+key;z=monthly[['월',p,c]].rename(columns={p:str(year-1),c:str(year)});z['월']=z['월'].astype(str)+'월';st.plotly_chart(px.bar(z,x='월',y=[str(year-1),str(year)],barmode='group',color_discrete_sequence=['#C2D3E5','#245B8C'],labels={'value':'수량(개)' if measure=='수량' else '금액(원)','variable':'연도'}),width='stretch',key='exec_chart_'+key)
    table(monthly,'monthly_comparison');st.caption('조회불완전 월은 비교 지표를 공란 처리하고 관측합계를 별도로 제공합니다. 금액은 확인분 합계이며 누락행을 함께 확인하세요.')
    st.header('03. 매장별 배분 · 판매 · 재고')
    sc=comparison(d,x,year,months,hq,True)
    if not sc.empty:
        # Require every selected month to be observed for period totals.
        nums=[k for k in sc if k.startswith(('전년 ','금년 ')) and pd.api.types.is_numeric_dtype(sc[k])];g=sc.groupby('매장')[nums].agg(lambda s:s.sum(min_count=len(s))).reset_index()
        for k in ['본사공급','ERP 판매','ERP 매출액']:
            g[k+' 증감']=g['금년 '+k]-g['전년 '+k];g[k+' 증감률(%)']=(g['금년 '+k]/g['전년 '+k].where(g['전년 '+k].gt(0))-1)*100
        for yy,prefix in [(year-1,'전년 '),(year,'금년 ')]:
            for day,label in [(pd.Timestamp(yy,1,1),'연초재고'),(pd.Timestamp(yy,b,1)+pd.offsets.MonthEnd(0),'기말재고')]:
                snap=snapshot(d,x['stock'],day)
                g[prefix+label]=np.nan if snap is None else g['매장'].map(snap.groupby('창고명')['재고수량'].sum() if not snap.empty else pd.Series(dtype=float)).fillna(0)
            # Only compare sale-through for full YTD and observed beginning stock; gross inbound not double counted with HQ supply.
            denom=g[prefix+'연초재고']+g[prefix+'전체 이동입고']-g[prefix+'전체 이동출고'];g[prefix+'판매율(%)']=g[prefix+'ERP 판매']/denom.where(denom.gt(0))*100 if a==1 else np.nan
            g.loc[g['매장'].eq(hq),prefix+'판매율(%)']=np.nan
        g['판매율 차이(%p)']=g['금년 판매율(%)']-g['전년 판매율(%)'];g['상태']=g['매장'].map(lambda w:'판매 미집계' if UNRECORDED(w) else 'ERP 조회 기준');g=g.sort_values('금년 ERP 판매',ascending=False)
        main=['매장','전년 본사공급','금년 본사공급','본사공급 증감률(%)','전년 ERP 판매','금년 ERP 판매','ERP 판매 증감','ERP 판매 증감률(%)','금년 ERP 매출액','금년 기말재고','상태'];table(g[main],'store_summary')
        # Keep supply and actual sales separate; both are net of reversals.
        z=g.loc[~g['매장'].eq(hq),['매장','금년 본사공급','금년 ERP 판매']].sort_values('금년 본사공급',ascending=True)
        if not z.empty:st.plotly_chart(px.bar(z,y='매장',x=['금년 본사공급','금년 ERP 판매'],orientation='h',barmode='group',height=max(400,31*len(z)),title='본사 공급과 실제 ERP 판매 비교',color_discrete_sequence=['#90B3D4','#245B8C'],labels={'value':'수량(개)','variable':'지표'}),width='stretch',key='exec_store_supply')
        with st.expander('본사 → 매장 배분 흐름도',expanded=True):
            dest=g.loc[~g['매장'].eq(hq)&g['금년 본사공급'].gt(0),['매장','금년 본사공급']].sort_values('금년 본사공급',ascending=False)
            if not dest.empty:
                nodes=[hq]+dest['매장'].tolist();values=dest['금년 본사공급'].tolist()
                sankey=go.Figure(go.Sankey(node=dict(label=nodes,pad=14,thickness=16,color=['#245B8C']+['#89ABCC']*len(dest)),link=dict(source=[0]*len(dest),target=list(range(1,len(nodes))),value=values,color='rgba(64,113,161,0.28)')))
                sankey.update_layout(height=max(410,28*len(dest)),margin=dict(l=10,r=10,t=12,b=10))
                st.plotly_chart(sankey,width='stretch',key='exec_sankey')
            else:st.info('확인된 양수 순공급 경로가 없습니다.')
            st.caption('선택 기간 본사 출고 → 각 매장 도착 순수량이 양수인 경로만 시각화. 음수·회수·기타 이동은 표에 유지합니다. 판매량으로 간주하지 않습니다.')
        with st.expander('매장별 전체 지표 및 다운로드'):table(g,'store_all');st.caption('매장 판매율 = ERP 판매 ÷ (연초재고 + 전체 이동입고 - 전체 이동출고), 1월부터 조회한 경우의 참고값. 직접 조달·조정 등 제외. 본사는 계산하지 않음.')
        store=st.selectbox('매장 선택 — 월별 비교 및 품목 순위에 적용',['전체']+g['매장'].tolist(),key='exec_store')
        sv=sc if store=='전체' else sc[sc['매장'].eq(store)]
        if store!='전체':
            for title,k in [('본사 공급','본사공급'),('ERP 판매','ERP 판매')]:
                st.plotly_chart(px.bar(sv,x='월',y=['전년 '+k,'금년 '+k],barmode='group',title=store+' · '+title,color_discrete_sequence=['#C2D3E5','#245B8C']),width='stretch',key='exec_store_'+k)
        table(sv,'store_months')
    else:store='전체';st.info('매장 기록 없음')
    st.header('04. 품목별 순위 및 증감 원인 후보')
    rank=rankings(d,x,m,year,months,hq,None if store=='전체' else store)
    level=st.radio('순위 집계 단위',['개별 품목코드','모델번호','소분류'],horizontal=True,key='exec_rank_level')
    if level!='개별 품목코드':
        rank=rank.assign(**{level:rank[level].replace('', '미분류')});numeric=[k for k in rank.select_dtypes(include='number').columns if k!='판매 증감률(%)'];rank=rank.groupby(level,as_index=False)[numeric].agg(lambda s:s.sum(min_count=1));rank['품목명']=rank[level];rank['품목코드']=rank[level];rank['판매 증감률(%)']=(rank['금년 판매']/rank['전년 판매'].where(rank['전년 판매'].gt(0))-1)*100
    for k in ['매입','본사공급','금년 판매','금년 매출액','기말재고']:
        denom=rank[k].sum(min_count=1);rank[k+' 구성비(%)']=rank[k]/denom*100 if pd.notna(denom) and denom>0 else np.nan
    options=['매입','매입액','본사공급','금년 판매','금년 매출액','기말재고','기말 참고원가','판매 증감'];rcols=st.columns(3);metric=rcols[0].selectbox('순위 기준',options,index=3,key='exec_rank_metric');direction=rcols[1].radio('정렬',['상위','하위'],horizontal=True,key='exec_rank_dir');n=rcols[2].selectbox('표시 개수',[10,20,30,50],key='exec_rank_n')
    top=rank.dropna(subset=[metric]).sort_values(metric,ascending=direction=='하위').head(n).copy();top['품목']=top['품목명']+' | '+top['품목코드']
    if not top.empty:st.plotly_chart(px.bar(top.iloc[::-1],x=metric,y='품목',orientation='h',height=max(360,27*len(top)),color_discrete_sequence=['#326EA5']),width='stretch',key='exec_rank_chart')
    else:st.info('선택 지표는 미집계 또는 자료가 없습니다.')
    table(rank.sort_values(metric,ascending=direction=='하위'),'sku_ranking')
    st.caption('품목별 판매 증감은 원인 자체가 아니라 원인 검토 대상입니다. 상품구성·공급·방문객·판매단가 변화 등을 추가로 확인하세요. 매장 선택 시 매입은 본사 단위이므로 표시하지 않습니다.')
    st.header('05. 원본 거래 및 수불 검증')
    lo=pd.Timestamp(year,a,1);hi=pd.Timestamp(year,b,1)+pd.offsets.MonthEnd(0)
    for key,title,cols in [('purchase','입고 일자·거래처',['거래일','거래처명','연결품목코드','품목명','수량','ERP금액']),('transfer','창고이동 상세',['거래일','출고창고명','입고창고명','연결품목코드','품목명','수량','참고원가']),('sales','판매 상세',['거래일','창고명','연결품목코드','품목명','수량','ERP금액']),('adjustment','재고조정 상세',['거래일','창고명','연결품목코드','품목명','수량','적요'])]:
        with st.expander(title):
            z=period(x[key],lo,hi);table(z[[k for k in cols if k in z]],'detail_'+key)
    with st.expander('월별 전체 창고이동 경로'):
        z=period(x['transfer'],lo,hi)
        if z.empty:st.info('해당 기간 이동 기록 없음 또는 조회불완전')
        else:
            z=z.assign(월=z['거래일'].dt.strftime('%Y-%m'));route=z.groupby(['월','출고창고명','입고창고명'],as_index=False)[['수량','참고원가']].sum(min_count=1);table(route,'route_month')
    with st.expander('현재고 창고·품목 상세'):
        z=snapshot(d,x['stock'],hi)
        if z is None:st.info('해당 기준일 재고 스냅샷 없음')
        else:table(z[[k for k in ['기준일','창고명','연결품목코드','품목명','재고수량','참고원가'] if k in z]],'stock_detail')
    st.caption('기존 상세 화면에서 스냅샷 간 수불 검증 및 미설명 차이 확인 가능. 상단 화면 전환을 사용하세요.')
    st.header('06. 종합 분석 의견')
    st.caption('임원 보고용 수동 메모 · 브라우저 세션에만 저장됩니다. 다운로드하여 보관하세요.')
    memo=st.text_area('분석 의견',height=210,placeholder='전년 대비 매입·공급·판매 차이 및 원인 검토 결과를 작성하세요.',key=f'exec_memo_{year}_{cat}_{a}_{b}')
    st.download_button('분석 의견 TXT 저장',memo.encode('utf-8-sig'),f'{cat}_{year}_분석의견.txt',key='exec_memo_save')
