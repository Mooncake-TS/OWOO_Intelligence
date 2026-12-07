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
        direct=routes(t,hq)[0];inc=by_store(t,'입고창고명');out=by_store(t,'출고창고명')
        fields={'ERP 판매':(by_store(sales),ok(d,'sales',lo,hi)),
                '조정판매':(by_store(proxy),ok(d,'adjustment',lo,hi)),
                '본사공급':(by_store(direct,'입고창고명'),ok(d,'transfer',lo,hi)),
                '이동입고':(inc,ok(d,'transfer',lo,hi)),'이동출고':(out,ok(d,'transfer',lo,hi)),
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
        z[p+' 판매가능 참고']=z[p+' 기초재고']+z[p+' 이동입고']-z[p+' 이동출고']
        z.loc[z.index==hq,p+' 판매가능 참고']=np.nan # HQ purchases not assigned in this view.
        z[p+' 판매율']=z[p+' 판매']/z[p+' 판매가능 참고'].where(z[p+' 판매가능 참고'].gt(0))*100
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

def delta_chart(z,label,value,unit):
    z=z.dropna(subset=[value]).sort_values(value).copy()
    fig=go.Figure(go.Bar(x=z[value],y=z[label],orientation='h',marker_color=[RED if v<0 else GREEN for v in z[value]],text=[f'{v:+,.0f}{unit}' for v in z[value]],textposition='outside',cliponaxis=False,hovertemplate='%{y}<br>%{x:+,.0f}'+unit+'<extra></extra>'))
    fig.add_vline(x=0,line_color='#94A3B8',line_width=1)
    a=min(0,z[value].min()) if len(z) else 0;b=max(0,z[value].max()) if len(z) else 0;span=max(b-a,1)
    fig.update_xaxes(range=[a-.27*span,b+.27*span],showgrid=False,showticklabels=False)
    fig.update_yaxes(autorange='reversed',automargin=True)
    fig.update_layout(template='plotly_white',height=max(280,90+len(z)*34),margin=dict(l=8,r=8,t=12,b=15),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(size=12,color='#24354B'))
    return fig

def fmt(v,unit='개'):
    return '—' if pd.isna(v) else f'{v:,.0f}{unit}'

def delta(v,prior,unit='개'):
    if pd.isna(v) or pd.isna(prior):return None
    return f'{v-prior:+,.0f}{unit}' + (f' ({(v/prior-1)*100:+.1f}%)' if prior>0 else '')

def render_kpis(st,cur,prev,summary,year,b):
    c=st.columns(3)
    c[0].metric('금년 ERP 매출액',fmt(cur['ERP 매출액'],'원'),delta(cur['ERP 매출액'],prev['ERP 매출액'],'원'))
    c[1].metric('금년 판매수량 (조정 포함)',fmt(summary['판매(조정포함)']));c[1].caption('확인 ERP + 조정판매')
    c[2].metric('ERP 판매수량 증감',fmt(cur['ERP 판매']-prev['ERP 판매']),delta(cur['ERP 판매'],prev['ERP 판매']));c[2].caption('동일 ERP 기준')
    c=st.columns(3);c[0].metric('당기 매입수량',fmt(cur['매입']),delta(cur['매입'],prev['매입']));c[1].metric(f'{b}월 말 전산재고',fmt(cur['기말재고']))
    q=summary['판매(조정포함)'];a=cur['판매가능수량'];c[2].metric('판매율 (수량)',f'{q/a*100:.1f}%' if pd.notna(q) and pd.notna(a) and a>0 else '—')

def render_diagnosis(st,d,x,m,cfg,year,months):
    a,b=months;hq=cfg['hq_warehouse'];z=store_diagnostics(d,x,cfg,year,months)
    amt,states=store_sales_amounts(d,x,year,months)
    st.subheader('매장별 판매금액 · 전년 대비')
    st.caption(f'{year-1}년 / {year}년 {a}~{b}월 · ERP 합계(VAT 포함)')
    if amt.empty:st.info('판매금액 자료 없음')
    else:st.plotly_chart(comparison_bars(amt,year,True),width='stretch',theme=None,key='exec_v26_amount',config={'displayModeBar':False})
    st.caption('조정판매 금액은 미확인으로 제외. 조회 불완전 시 증감 미산출.')
    st.subheader('어느 매장이 판매 감소에 영향을 주었나?')
    comparable=z.loc[~z['매장'].map(UNRECORDED)&z['ERP 판매 증감'].notna()].copy()
    comparable=comparable[comparable['ERP 판매 증감'].ne(0)]
    if not comparable.empty:
        worst=comparable.sort_values('ERP 판매 증감').iloc[0];net=comparable['ERP 판매 증감'].sum();gross=-comparable['ERP 판매 증감'].clip(upper=0).sum()
        if worst['ERP 판매 증감']<0:st.markdown(f"**최대 감소 창고: {worst['매장']} · {worst['ERP 판매 증감']:+,.0f}개** (비교 가능 창고의 총 감소 {gross:,.0f}개 중 {-worst['ERP 판매 증감']/gross*100:.1f}%)")
        st.caption(f'비교 가능한 창고의 순증감 {net:+,.0f}개 · ERP 동등 기준; 조정판매 매장 제외')
        st.plotly_chart(delta_chart(comparable,'매장','ERP 판매 증감','개'),width='stretch',theme=None,key='exec_v26_delta',config={'displayModeBar':False})
    else:st.info('비교 가능한 판매 증감 기록 없음')
    st.subheader('왜 덜 팔렸나? · 매장별 원인 점검')
    names=z['매장'].tolist()
    if names:
        default=comparable.sort_values('ERP 판매 증감')['매장'].iloc[0] if not comparable.empty else names[0]
        store=st.selectbox('분석 매장',names,index=names.index(default),key='exec_v26_store');r=z.set_index('매장').loc[store]
        c=st.columns(3)
        c[0].metric('확인 판매수량',fmt(r['금년 판매']),delta(r['금년 판매'],r['전년 판매']) if not UNRECORDED(store) else None)
        c[1].metric('본사 공급수량',fmt(r['금년 본사공급']),delta(r['금년 본사공급'],r['전년 본사공급']))
        c[2].metric('기말 전산재고',fmt(r['금년 기말재고']),delta(r['금년 기말재고'],r['전년 기말재고']))
        if pd.isna(r['전년 기말재고']):c[2].caption('전년 동월 말 스냅샷 없음')
        c=st.columns(2)
        c[0].metric('판매가능 참고수량',fmt(r['금년 판매가능 참고']),delta(r['금년 판매가능 참고'],r['전년 판매가능 참고']))
        rate=r['금년 판매율'];old=r['전년 판매율'];c[1].metric('참고 판매율',f'{rate:.1f}%' if pd.notna(rate) else '—',f'{rate-old:+.1f}%p' if pd.notna(rate) and pd.notna(old) and not UNRECORDED(store) else None)
        st.caption('참고 판매가능수량 = 기초재고 + 전체 이동입고 − 전체 이동출고. 기타 조정·자가사용·폐기 및 직접 매입은 별도이며 본사에는 이 참고지표를 적용하지 않습니다.')
        measures=['기초재고','본사공급','판매','기말재고'];lab=['기초재고','본사 공급','확인 판매','기말 전산재고']
        bars=pd.DataFrame({'항목':lab,'전년':[r['전년 '+k] for k in measures],'금년':[r['금년 '+k] for k in measures]});bars['증감']=bars['금년']-bars['전년']
        if UNRECORDED(store):bars.loc[bars['항목'].eq('확인 판매'),'증감']=np.nan
        st.plotly_chart(comparison_bars(bars,year),width='stretch',theme=None,key='exec_v26_supply',config={'displayModeBar':False})
        st.caption('본사 공급은 본사→해당 창고의 순이동량. 기초재고와 전체 이동 입·출고는 상세 분석에서 확인 가능. 공급량만으로 품절이나 판매 부진 원인을 확정할 수 없습니다.')
        v=visitor_effect(d,x,cfg,store,year,months,names)
        if v:
            c=st.columns(2);c[0].metric('입장객 (대응월)',fmt(v['cv'],'명'),delta(v['cv'],v['pv'],'명'));c[1].metric('입장객 천 명당 판매',f"{v['cr']:,.1f}개",f"{v['cr']-v['pr']:+,.1f}개")
            effects=pd.DataFrame({'항목':['입장객 변화분','고객당 판매 변화분'],'증감':[v['traffic'],v['efficiency']]})
            st.plotly_chart(delta_chart(effects,'항목','증감','개'),width='stretch',theme=None,key='exec_v26_visitor',config={'displayModeBar':False})
            st.caption(f"{v['facility']} · 전년/금년 모두 입장객과 ERP 판매가 확인된 동일 {v['months']}개월. 두 효과의 합은 해당 대응월 판매 증감 {v['cq']-v['pq']:+,.0f}개이며 인과관계 확정이 아닌 산술 분해입니다.")
        else:st.caption('입장객 대응 자료 없음 또는 조정판매 매장: 고객 대비 판매 비교 제외.')
        if UNRECORDED(store):st.caption('조정판매는 확인된 감소량이며 실제 판매월 및 전년 동등 자료가 불명확합니다.')
        elif pd.notna(r['금년 판매']) and pd.notna(r['전년 판매']) and r['금년 판매']<r['전년 판매']:
            notes=[]
            if v and v['cv']<v['pv']:notes.append('대응월 입장객 감소')
            if v and v['cr']<v['pr']:notes.append('대응월 고객당 판매 감소')
            if pd.notna(r['금년 본사공급']) and pd.notna(r['전년 본사공급']) and r['금년 본사공급']<r['전년 본사공급']:notes.append('본사 공급 감소')
            if pd.notna(r['금년 기말재고']) and r['금년 기말재고']>0:notes.append('기말 재고 잔존')
            if notes:st.markdown('**확인할 단서:** '+ ' · '.join(notes))
    st.subheader('어떤 품목이 문제인가?')
    pick=st.selectbox('품목 분석 범위',['전체']+names,key='exec_v26_rank_store')
    mode=st.radio('순위 기준',['판매 감소 TOP 10','판매 증가 TOP 10','판매량 TOP 10','잔여재고 TOP 10'],horizontal=True,key='exec_v26_rank_mode')
    r=product_ranking(d,x,m,year,months,hq,None if pick=='전체' else pick)
    if mode.startswith('판매 감소') or mode.startswith('판매 증가'):
        k='판매 증감';r=r[r[k].lt(0)] if mode.startswith('판매 감소') else r[r[k].gt(0)];r=r.sort_values(k,ascending=mode.startswith('판매 감소')).head(10)
        st.caption('동일 ERP 판매 기준. 전년 조정자료 미확보로 조정판매 증감은 비교하지 않습니다.')
        if not r.empty:st.plotly_chart(delta_chart(r,'항목',k,'개'),width='stretch',theme=None,key='exec_v26_rank_delta',config={'displayModeBar':False})
    else:
        k='확인 판매' if mode.startswith('판매량') else '기말재고';r=r[r[k].gt(0)].nlargest(10,k)
        if not r.empty:
            fig=go.Figure(go.Bar(x=r[k],y=r['항목'],orientation='h',marker_color=BLUE,text=[fmt(v) for v in r[k]],textposition='outside',cliponaxis=False));fig.update_yaxes(autorange='reversed',automargin=True);fig.update_xaxes(range=[0,max(r[k])*1.35],showgrid=False,showticklabels=False);fig.update_layout(template='plotly_white',height=max(280,80+len(r)*39),margin=dict(l=8,r=8,t=15,b=15));st.plotly_chart(fig,width='stretch',theme=None,key='exec_v26_rank_abs',config={'displayModeBar':False})
    if r.empty:st.info('해당 조건의 비교 가능한 품목이 없습니다.')
