"""Executive diagnosis: observed sales, comparable ERP deltas and matched visitor months."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from .executive_flow import period, ok, snapshot, routes, UNRECORDED, rankings, report_sales, yearly
from .executive_charts_v251 import store_sales_amounts, comparison_bars
from .store_performance import mapping_options

BLUE='#2563EB'; GREY='#CBD5E1'; RED='#EF4444'; GREEN='#10B981'; MUTED='#64748B'

def bounds(y,months):
    return pd.Timestamp(y,months[0],1),pd.Timestamp(y,months[1],1)+pd.offsets.MonthEnd(0)

def by_store(f,col='창고명',value='수량'):
    if f.empty or col not in f or value not in f:return pd.Series(dtype=float)
    return f.groupby(col)[value].agg(lambda v:v.sum(min_count=1) if v.notna().all() else np.nan)

def store_diagnostics(d,x,cfg,year,months):
    """Opening snapshots and supply are distinct from sales. Missing snapshots are NaN."""
    hq=cfg['hq_warehouse']; all_data={}; active=set()
    for y,p in ((year-1,'전년'),(year,'금년')):
        lo,hi=bounds(y,months)
        opening=snapshot(d,x['stock'],lo if months[0]==1 else lo-pd.Timedelta(days=1))
        closing=snapshot(d,x['stock'],hi)
        sales=period(x['sales'],lo,hi);proxy=period(x['proxy_sales'],lo,hi)
        adj=period(x['adjustment'],lo,hi);t=period(x['transfer'],lo,hi)
        purchase=period(x.get('purchase',pd.DataFrame()),lo,hi).copy()
        if '창고명' not in purchase:purchase['창고명']=hq
        else:purchase['창고명']=purchase['창고명'].fillna('').replace('',hq)
        direct=routes(t,hq)[0];inc=by_store(t,'입고창고명');out=by_store(t,'출고창고명')
        other_adj=period(x.get('other_adjustment',adj.loc[~(adj['창고명'].map(UNRECORDED)&adj['수량'].lt(0))] if not adj.empty else adj),lo,hi)
        su=period(x.get('self_use',pd.DataFrame()),lo,hi)
        disp=period(x.get('disposal',pd.DataFrame()),lo,hi)
        # No warehouse allocation is invented for disposal records without a warehouse.
        jan=period(sales,lo,lo) if months[0]==1 else sales.iloc[:0]
        fields={'ERP 판매':(by_store(sales),ok(d,'sales',lo,hi)),
                '조정판매':(by_store(proxy),ok(d,'adjustment',lo,hi)),
                '본사공급':(by_store(direct,'입고창고명'),ok(d,'transfer',lo,hi)),
                '매입':(by_store(purchase),'purchase' in x and ok(d,'purchase',lo,hi)),
                '이동입고':(inc,ok(d,'transfer',lo,hi)),'이동출고':(out,ok(d,'transfer',lo,hi)),
                '기타 재고조정':(by_store(other_adj),ok(d,'adjustment',lo,hi)),
                '자가사용':(by_store(su), 'self_use' in x and ok(d,'self_use',lo,hi)),
                '창고확인 폐기':(by_store(disp), 'disposal' in x and ok(d,'disposal',lo,hi)),
                '기초일 ERP 판매':(by_store(jan),ok(d,'sales',lo,hi) and months[0]==1),
                '기초재고':(by_store(opening,value='재고수량') if opening is not None else pd.Series(dtype=float),opening is not None),
                '기말재고':(by_store(closing,value='재고수량') if closing is not None else pd.Series(dtype=float),closing is not None)}
        for s,_ in fields.values():active.update(s[s.fillna(0).ne(0)].index)
        all_data[p]=(fields,set(adj['창고명'].unique()) if '창고명' in adj else set())
    active=sorted(str(w) for w in active if str(w).strip())
    z=pd.DataFrame(index=pd.Index(active,name='매장'))
    for p,(fields,events) in all_data.items():
        for label,(s,covered) in fields.items():
            z[p+' '+label]=s.reindex(z.index,fill_value=0) if covered else np.nan
        special=z.index.map(UNRECORDED);z[p+' 판매']=z[p+' ERP 판매']
        # For special stores, only observed decrease adjustments are counted; no event = unknown.
        known=z[p+' 조정판매'].where(z.index.isin(events))
        z.loc[special,p+' 판매']=known.loc[special]
        # Keep any actual ERP transactions as well, if present, without inventing a count.
        actual=z.loc[special,p+' ERP 판매'];z.loc[special,p+' 판매']=z.loc[special,p+' 판매'].add(actual.where(actual.ne(0)),fill_value=0)
        # For shops without direct purchase data, the established HQ receiving rule assigns no purchases.
        buy=z[p+' 매입'].copy()
        # Raw purchase exports have no warehouse field; all such purchases belong to HQ.
        if '창고명' not in x.get('purchase',pd.DataFrame()):
            buy.loc[z.index!=hq]=0
        z[p+' 판매가능 참고']=z[p+' 기초재고']+buy+z[p+' 이동입고']-z[p+' 이동출고']
        z[p+' 판매율']=z[p+' 판매']/z[p+' 판매가능 참고'].where(z[p+' 판매가능 참고'].gt(0))*100
        z[p+' 기타 순이동']=z[p+' 이동입고']-z[p+' 이동출고']-z[p+' 본사공급']
        z[p+' 계산재고']=z[p+' 판매가능 참고']-z[p+' 판매']+z[p+' 기타 재고조정']-z[p+' 자가사용']-z[p+' 창고확인 폐기']
        z[p+' 재고차이']=z[p+' 기말재고']-z[p+' 계산재고']
        z[p+' 단순 재고차이']=z[p+' 기말재고']-(z[p+' 기초재고']+z[p+' 본사공급']-z[p+' 판매'])
    z['판매 증감']=z['금년 판매']-z['전년 판매']
    z['ERP 판매 증감']=z['금년 ERP 판매']-z['전년 ERP 판매']
    return z.reset_index()

def visitor_effect(d,x,cfg,store,year,months,stores):
    """Only matched positive-visitor, complete ERP months. No causal claim."""
    if UNRECORDED(store):return None
    v=d.get('visitors',pd.DataFrame())
    if v.empty:return None
    facility=mapping_options(d,cfg,stores).get(store)
    if not facility:return None
    v=v[v['시설명'].eq(facility)].copy();v['월']=pd.to_datetime(v['월']).dt.to_period('M')
    v=v.loc[~v.duplicated('월',False)].set_index('월')['입장객수']
    s=x['sales'];s=s[s['창고명'].eq(store)] if '창고명' in s else s.iloc[:0]
    rows=[]
    for mo in range(months[0],months[1]+1):
        row=[]
        for y in (year-1,year):
            lo,hi=bounds(y,(mo,mo));n=v.get(pd.Period(lo,'M'),np.nan);q=period(s,lo,hi)
            if not ok(d,'sales',lo,hi) or pd.isna(n) or n<=0 or ('수량' not in q) or q['수량'].isna().any():break
            row.extend([float(n),float(q['수량'].sum())])
        if len(row)==4:rows.append(row)
    if not rows:return None
    pv,pq,cv,cq=np.sum(rows,axis=0);pr=pq/pv;cr=cq/cv
    return {'months':len(rows),'pv':pv,'cv':cv,'pq':pq,'cq':cq,'pr':pr*1000,'cr':cr*1000,'traffic':(cv-pv)*pr,'efficiency':cv*(cr-pr),'facility':facility}

def product_ranking(d,x,m,year,months,hq,store=None):
    r=rankings(d,x,m,year,months,hq,store)
    # Observed combined sales for current year, never use missing adjustment data as evidence of zero.
    r['확인 판매']=r[['금년 판매','금년 조정판매']].sum(axis=1,min_count=1)
    if store is not None and UNRECORDED(store):r['확인 판매']=r['금년 판매(조정포함)']
    r['항목']=r['품목명'].fillna('').astype(str)+' · '+r['품목코드'].astype(str)
    return r

def delta_chart(z,label,value,unit,sort=True):
    z=z.dropna(subset=[value]).copy()
    if sort:z=z.sort_values(value)
    fig=go.Figure(go.Bar(x=z[value],y=z[label],orientation='h',marker_color=[RED if v<0 else GREEN for v in z[value]],text=[f'{v:+,.0f}{unit}' for v in z[value]],textposition='outside',cliponaxis=False,hovertemplate='%{y}<br>%{x:+,.0f}'+unit+'<extra></extra>'))
    fig.add_vline(x=0,line_color='#94A3B8',line_width=1)
    a=min(0,z[value].min()) if len(z) else 0;b=max(0,z[value].max()) if len(z) else 0;span=max(b-a,1)
    fig.update_xaxes(range=[a-.27*span,b+.27*span],showgrid=False,showticklabels=False)
    fig.update_yaxes(autorange='reversed',automargin=True)
    fig.update_layout(template='plotly_white',height=max(280,90+len(z)*34),margin=dict(l=8,r=8,t=12,b=15),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(size=12,color='#24354B'))
    return fig

def visitor_waterfall(v,year):
    """Four steps with signed floating bars; the final total is anchored at zero."""
    labels=[f'{year-1}년 판매수량','입장객 변화분','고객당 판매 변화분',f'{year}년 판매수량']
    vals=[v['pq'],v['traffic'],v['efficiency'],v['cq']]
    starts=[0,v['pq'],v['pq']+v['traffic'],0]
    ends=[v['pq'],v['pq']+v['traffic'],v['cq'],v['cq']]
    colors=[GREY,RED if vals[1]<0 else GREEN,RED if vals[2]<0 else GREEN,BLUE]
    fig=go.Figure()
    for i,(label,value,start,end,color) in enumerate(zip(labels,vals,starts,ends,colors)):
        fig.add_trace(go.Bar(x=[i],y=[abs(end-start)],base=[min(start,end)],width=.68,marker_color=color,showlegend=False,customdata=[value],hovertemplate=label+'<br>%{customdata:,.2f}개<extra></extra>'))
        text=f'{value:+,.0f}개' if i in (1,2) else f'{value:,.0f}개'
        fig.add_annotation(x=i,y=max(start,end),text='<b>'+text+'</b>',showarrow=False,yshift=15,font=dict(size=17,color=('#B91C1C' if value<0 else '#047857') if i in (1,2) else '#24354B'))
        if i<3:fig.add_shape(type='line',x0=i+.34,x1=i+1-.34,y0=end,y1=end,line=dict(color='#94A3B8',dash='dot',width=2))
    lo=min(0,*starts,*ends);hi=max(0,*starts,*ends);span=max(hi-lo,1)
    fig.update_xaxes(tickmode='array',tickvals=list(range(4)),ticktext=[labels[0].replace(' 판매','<br>판매'),'입장객<br>변화분','고객당 판매<br>변화분',labels[3].replace(' 판매','<br>판매')],range=[-.55,3.55],fixedrange=True)
    fig.update_yaxes(range=[lo-.05*span,hi+.23*span],showticklabels=False,gridcolor='#E2E8F0',zeroline=True,zerolinecolor='#CBD5E1',fixedrange=True)
    fig.update_layout(template='plotly_white',height=365,margin=dict(l=12,r=12,t=28,b=60),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(size=13,color='#24354B'),barmode='overlay')
    return fig


def render_visitor_detail(st,v,year):
    pv,cv,pq,cq=(v[k] for k in ('pv','cv','pq','cq'))
    traffic,eff=v['traffic'],v['efficiency'];total=cq-pq
    st.markdown(f'**판매수량 차이분석 | 입장객 자료가 일치하는 {v["months"]}개월**')
    c=st.columns(3)
    c[0].metric(f'{year-1}년 비교 판매수량',fmt(pq))
    c[1].metric(f'{year}년 비교 판매수량',fmt(cq))
    c[2].metric('판매수량 증감',fmt(total),delta(cq,pq))
    c=st.columns(2)
    c[0].metric('입장객',fmt(cv,'명'),delta(cv,pv,'명'))
    c[1].metric('입장객 천 명당 판매',f"{v['cr']:,.1f}개",f"{v['cr']-v['pr']:+,.1f}개")
    effects=pd.DataFrame({'항목':['입장객 변화분','고객당 판매 변화분'],'증감':[traffic,eff]})
    st.plotly_chart(delta_chart(effects,'항목','증감','개',sort=False),width='stretch',theme=None,key='exec_v26_visitor',config={'displayModeBar':False})
    st.plotly_chart(visitor_waterfall(v,year),width='stretch',theme=None,key='exec_v264_waterfall',config={'displayModeBar':False})
    st.markdown('**① 입장객 변화분**')
    st.markdown('입장객 증감 × 전년 고객당 판매량')
    st.markdown(f'({cv:,.0f} − {pv:,.0f}) × ({pq:,.0f} ÷ {pv:,.0f}) = **{traffic:+,.0f}개**')
    st.markdown('**② 고객당 판매 변화분**')
    st.markdown('고객당 판매량 증감 × 금년 입장객')
    st.markdown(f'(({cq:,.0f} ÷ {cv:,.0f}) − ({pq:,.0f} ÷ {pv:,.0f})) × {cv:,.0f} = **{eff:+,.0f}개**')
    st.markdown(f'**합계: {traffic:+,.0f}개 + ({eff:+,.0f}개) = {total:+,.0f}개**' if round(traffic)+round(eff)==round(total) else f'**전체 판매수량 증감: {total:+,.0f}개** (각 변화분은 반올림 표시)')
    if total<0 and traffic<=0 and eff<=0:
        st.markdown(f'전체 판매 감소 중 입장객 변화분 **{traffic/total*100:.1f}%**, 고객당 판매 변화분 **{eff/total*100:.1f}%**')
    st.markdown('고객당 판매 변화분은 입장객 변화만으로 설명되지 않는 판매 증감입니다. 공급량·품목 구성 등 추가 확인이 필요합니다.')


def fmt(v,unit='개'):
    return '—' if pd.isna(v) else f'{v:,.0f}{unit}'

def delta(v,prior,unit='개'):
    if pd.isna(v) or pd.isna(prior):return None
    return f'{v-prior:+,.0f}{unit}' + (f' ({(v/prior-1)*100:+.1f}%)' if prior>0 else '')

def render_kpis(st,cur,prev,summary,year,b):
    c=st.columns(3)
    c[0].metric('금년 ERP 판매금액',fmt(cur['ERP 매출액'],'원'))
    c[1].metric('전년 대비 판매금액 증감',fmt(cur['ERP 매출액']-prev['ERP 매출액'],'원'),delta(cur['ERP 매출액'],prev['ERP 매출액'],'원'))
    c[2].metric('금년 판매수량 (조정 포함)',fmt(summary['판매(조정포함)']))
    c=st.columns(3)
    c[0].metric('전년 대비 판매수량 증감 (ERP)',fmt(cur['ERP 판매']-prev['ERP 판매']),delta(cur['ERP 판매'],prev['ERP 판매']))
    c[1].metric(f'{b}월 말 전산재고',fmt(cur['기말재고']))
    q=summary['판매(조정포함)'];a=cur['판매가능수량'];c[2].metric('판매율',f'{q/a*100:.1f}%' if pd.notna(q) and pd.notna(a) and a>0 else '—')

def render_diagnosis(st,d,x,m,cfg,year,months):
    a,b=months;hq=cfg['hq_warehouse'];z=store_diagnostics(d,x,cfg,year,months)
    amt,states=store_sales_amounts(d,x,year,months)
    st.subheader('2. 매장별 판매금액 비교 (ERP)')
    if amt.empty:st.info('판매금액 자료 없음')
    else:st.plotly_chart(comparison_bars(amt,year,True),width='stretch',theme=None,key='exec_v26_amount',config={'displayModeBar':False})
    st.subheader('3. 어느 매장이 판매 감소에 영향을 주었나? (ERP)')
    comparable=z.loc[~z['매장'].map(UNRECORDED)&z['ERP 판매 증감'].notna()].copy()
    comparable=comparable[comparable['ERP 판매 증감'].ne(0)]
    if not comparable.empty:
        worst=comparable.sort_values('ERP 판매 증감').iloc[0];net=comparable['ERP 판매 증감'].sum();gross=-comparable['ERP 판매 증감'].clip(upper=0).sum()
        if worst['ERP 판매 증감']<0:st.markdown(f"**최대 감소 창고: {worst['매장']} · {worst['ERP 판매 증감']:+,.0f}개** (비교 가능 창고의 총 감소 {gross:,.0f}개 중 {-worst['ERP 판매 증감']/gross*100:.1f}%)")
        st.plotly_chart(delta_chart(comparable,'매장','ERP 판매 증감','개'),width='stretch',theme=None,key='exec_v26_delta',config={'displayModeBar':False})
    else:st.info('비교 가능한 판매 증감 기록 없음')
    st.subheader('4. 왜 덜 팔렸나?')
    names=z['매장'].tolist()
    if names:
        default=comparable.sort_values('ERP 판매 증감')['매장'].iloc[0] if not comparable.empty else names[0]
        store=st.selectbox('분석 매장',names,index=names.index(default),key='exec_v26_store');r=z.set_index('매장').loc[store]
        st.markdown(f'**{a}–{b}월 누적 판매수량 비교**')
        c=st.columns(3)
        prior,now=r['전년 판매'],r['금년 판매']
        comparable_qty=not UNRECORDED(store) and pd.notna(prior) and pd.notna(now)
        c[0].metric(f'{year-1}년 판매수량',fmt(prior))
        c[1].metric(f'{year}년 판매수량',fmt(now))
        c[2].metric('전년 대비 증감',fmt(now-prior) if comparable_qty else '—',delta(now,prior) if comparable_qty else None)
        if UNRECORDED(store):st.markdown('조정판매 확인분 기준 · 전년 동등 비교 불가')
        c=st.columns(3)
        c[0].metric('확인 판매수량',fmt(r['금년 판매']),delta(r['금년 판매'],r['전년 판매']) if not UNRECORDED(store) else None)
        c[1].metric('본사 공급수량',fmt(r['금년 본사공급']),delta(r['금년 본사공급'],r['전년 본사공급']))
        c[2].metric('기말 전산재고',fmt(r['금년 기말재고']),delta(r['금년 기말재고'],r['전년 기말재고']))
        c=st.columns(2)
        c[0].metric('판매가능수량',fmt(r['금년 판매가능 참고']),delta(r['금년 판매가능 참고'],r['전년 판매가능 참고']))
        rate=r['금년 판매율'];old=r['전년 판매율'];c[1].metric('판매율',f'{rate:.1f}%' if pd.notna(rate) else '—',f'{rate-old:+.1f}%p' if pd.notna(rate) and pd.notna(old) and not UNRECORDED(store) else None)
        measures=['기초재고','매입','본사공급','기타 순이동','판매가능 참고','판매','기타 재고조정','자가사용','창고확인 폐기','계산재고','기말재고'];lab=['기초재고','매입','본사 공급','기타 순이동','판매가능수량','판매수량','기타 재고조정','자가사용','창고확인 폐기','계산재고','기말 전산재고']
        bars=pd.DataFrame({'항목':lab,'전년':[r['전년 '+k] for k in measures],'금년':[r['금년 '+k] for k in measures]});bars['증감']=bars['금년']-bars['전년']
        # Keep the chart compact: zero-only ancillary rows can be omitted.
        ancillary=bars['항목'].isin(['매입','기타 순이동','자가사용','창고확인 폐기'])
        bars=bars.loc[~(ancillary & bars[['전년','금년']].fillna(0).eq(0).all(axis=1))]
        if UNRECORDED(store):bars.loc[bars['항목'].isin(['판매수량','계산재고']),'증감']=np.nan
        st.plotly_chart(comparison_bars(bars,year),width='stretch',theme=None,key='exec_v26_supply',config={'displayModeBar':False})
        calc=r['금년 계산재고'];gap=r['금년 재고차이']
        gap_text='—' if pd.isna(gap) else f'{gap:+,.0f}개'
        st.markdown(f'**계산재고 {fmt(calc)} · 전산재고 {fmt(r["금년 기말재고"])} · 재고 차이(전산−계산) {gap_text}**')
        simple=r['금년 단순 재고차이']
        if store!=hq and pd.notna(simple):
            st.markdown(f'**기초재고 + 본사 공급 − 판매:** {fmt(r["금년 기초재고"]+r["금년 본사공급"]-r["금년 판매"])} · 전산과 차이 **{simple:+,.0f}개**')
        if pd.notna(gap):
            jan=r['금년 기초일 ERP 판매']
            if gap!=0 and pd.notna(jan) and abs(gap-jan)<1e-8:
                st.markdown(f'1월 1일 판매 {jan:,.0f}개와 차이 일치 (조회 시점 확인 필요)')
        else:
            st.markdown('**수불 차이 산출 불가:** 일부 수불 자료 또는 재고 스냅샷 미확인')
        v=visitor_effect(d,x,cfg,store,year,months,names)
        if v:
            render_visitor_detail(st,v,year)
        else:
            st.markdown('입장객 변화분과 고객당 판매 변화분은 비교 가능한 입장객·ERP 판매자료가 없어 산출하지 않습니다.')
        if not UNRECORDED(store) and pd.notna(r['금년 판매']) and pd.notna(r['전년 판매']) and r['금년 판매']<r['전년 판매']:
            notes=[]
            if v and v['cv']<v['pv']:notes.append('대응월 입장객 감소')
            if v and v['cr']<v['pr']:notes.append('대응월 고객당 판매 감소')
            if pd.notna(r['금년 본사공급']) and pd.notna(r['전년 본사공급']) and r['금년 본사공급']<r['전년 본사공급']:notes.append('본사 공급 감소')
            if pd.notna(r['금년 기말재고']) and r['금년 기말재고']>0:notes.append('기말 재고 잔존')
            if notes:st.markdown('**확인할 단서:** '+ ' · '.join(notes))
    st.subheader('5. 어떤 품목이 문제인가?')
    pick=st.selectbox('품목 분석 범위',['전체']+names,key='exec_v26_rank_store')
    mode=st.radio('순위 기준 (증감은 ERP 판매 기준)',['판매 감소 TOP 10','판매 증가 TOP 10','판매량 TOP 10','잔여재고 TOP 10'],horizontal=True,key='exec_v26_rank_mode')
    r=product_ranking(d,x,m,year,months,hq,None if pick=='전체' else pick)
    if mode.startswith('판매 감소') or mode.startswith('판매 증가'):
        k='판매 증감';r=r[r[k].lt(0)] if mode.startswith('판매 감소') else r[r[k].gt(0)];r=r.sort_values(k,ascending=mode.startswith('판매 감소')).head(10)
        if not r.empty:st.plotly_chart(delta_chart(r,'항목',k,'개'),width='stretch',theme=None,key='exec_v26_rank_delta',config={'displayModeBar':False})
    else:
        k='확인 판매' if mode.startswith('판매량') else '기말재고';r=r[r[k].gt(0)].nlargest(10,k)
        if not r.empty:
            fig=go.Figure(go.Bar(x=r[k],y=r['항목'],orientation='h',marker_color=BLUE,text=[fmt(v) for v in r[k]],textposition='outside',cliponaxis=False));fig.update_yaxes(autorange='reversed',automargin=True);fig.update_xaxes(range=[0,max(r[k])*1.35],showgrid=False,showticklabels=False);fig.update_layout(template='plotly_white',height=max(280,80+len(r)*39),margin=dict(l=8,r=8,t=15,b=15));st.plotly_chart(fig,width='stretch',theme=None,key='exec_v26_rank_abs',config={'displayModeBar':False})
    if r.empty:st.info('해당 조건의 비교 가능한 품목이 없습니다.')
