"""Visual executive report for swimwear. No raw data tables, no cache side effects."""
import html
import pandas as pd
import numpy as np
import altair as alt
import streamlit as st
from .swimwear import GROUPS, store_options
from .flow_view import display_chart, chart_domain, horizontal_bar, won, qty

INK='#24354B'; MUTED='#64748B'; BLUE='#3978CF'
COLORS=['#3978CF','#A076CF','#31A6A0','#E3A04C','#A9B5C5']
COLOR=dict(zip(GROUPS,COLORS))


def fmt(v,field):return qty(v) if field=='수량' else won(v)

def fmtpct(v):return '—' if pd.isna(v) else f'{v:.1%}'

def field_title(field):return '판매수량(개)' if field=='수량' else '판매금액(원)'


def flow(total,categories,complete,missing,title):
    esc=lambda v:html.escape(str(v))
    colors=COLOR; t=total['수량']; amt=total['공급가액']
    rows=categories.loc[categories['구분'].ne('미분류')|categories[['수량','공급가액']].fillna(0).ne(0).any(axis=1)]
    ok=complete and not missing['수량'] and pd.notna(t) and t>0 and rows['수량'].notna().all() and rows['수량'].ge(0).all()
    segments=''; cards=''
    for _,r in rows.iterrows():
        g=r['구분'];c=colors[g];q=r['수량'];share=q/t if ok else np.nan
        if ok and q>0:segments+=f'<div title="{esc(g)} {esc(qty(q))} ({fmtpct(share)})" style="width:{share*100:.8f}%;background:{c};display:flex;align-items:center;justify-content:center;color:white;overflow:hidden;font-weight:700;font-size:14px;white-space:nowrap;">{fmtpct(share) if share>=.09 else ""}</div>'
        cards+=f'<div style="flex:1 1 170px;min-width:0;padding:15px 16px;border:1px solid #E1E7EF;border-top:4px solid {c};border-radius:9px;background:#fff;box-sizing:border-box;"><div style="font-size:14px;color:{c};font-weight:750;">{esc(g)}</div><div style="font-size:clamp(20px,2vw,28px);font-weight:750;margin-top:8px;color:{INK};">{esc(qty(q))}</div><div style="color:{INK};font-weight:650;margin:4px 0;font-size:15px;">{esc(won(r["공급가액"]))}</div><div style="font-size:12px;color:{MUTED};">수량 비중 {fmtpct(share)}</div></div>'
    strip=f'<div style="display:flex;height:34px;border-radius:7px;overflow:hidden;margin:18px 0 6px;">{segments}</div>' if ok else '<div style="font-size:12px;color:#64748B;margin:12px 0;">자료 누락·음수 판매 등으로 구성비를 산출하지 않습니다.</div>'
    html_out=f'<div style="background:#fff;border:1px solid #E1E7EF;border-radius:12px;padding:20px 24px;color:{INK};"><div style="font-size:14px;color:{MUTED};font-weight:650;">{esc(title)}</div><div style="display:flex;gap:30px;flex-wrap:wrap;align-items:baseline;margin-top:8px;"><div><div style="font-size:12px;color:{MUTED};">총 판매수량</div><b style="font-size:34px;">{esc(qty(t))}</b></div><div><div style="font-size:12px;color:{MUTED};">총 판매금액</div><b style="font-size:29px;">{esc(won(amt))}</b></div><div><div style="font-size:12px;color:{MUTED};">평균 판매단가</div><b style="font-size:22px;">{esc(won(total["평균판매단가"]))}</b></div></div>{strip}<div style="text-align:center;color:#94A3B8;font-size:24px;line-height:1.25;margin:5px 0;">↓</div><div style="display:flex;gap:10px;flex-wrap:wrap;">{cards}</div></div>'
    st.markdown(html_out,unsafe_allow_html=True)


def yoy(current,prior,complete,prior_complete,missing,prior_missing,period):
    if not complete or not prior_complete:
        st.caption('전년 동기 비교: 두 기간의 판매 조회범위가 완전하지 않아 비교하지 않습니다.');return
    cells=st.columns(2)
    for col,f,label in zip(cells,['수량','공급가액'],['판매수량 전년 동기','판매금액 전년 동기']):
        with col:
            a,b=current[f],prior[f];ok=pd.notna(a) and pd.notna(b) and b>0 and not missing[f] and not prior_missing[f]
            st.metric(label,fmt(a,f),f'{(a/b-1)*100:+.1f}%' if ok else None)
            st.caption(f'전년 {fmt(b,f)}'+(' · 수치 누락 등으로 증감률 미산출' if not ok else ''))
    st.caption(f'비교기간: {period[0].date()} ~ {period[1].date()} · 동일 판매창고 범위')


def monthly(frame,field):
    if frame.empty:return
    order=frame['월'].unique().tolist();z=frame.loc[frame[field].notna()].copy()
    if z.empty:st.info('표시할 월별 실적이 없습니다.');return
    total=z.groupby('월',as_index=False)[field].sum(min_count=1)
    total['라벨']=total[field].map(lambda v:fmt(v,field));z['순서']=z['구분'].map({g:i for i,g in enumerate(GROUPS)})
    # Signed returns use independent diverging stacks; total labels are on the positive top.
    top=z.assign(positive=z[field].clip(lower=0)).groupby('월',as_index=False)['positive'].sum()
    total=total.merge(top,on='월',validate='one_to_one');lo=z.assign(negative=z[field].clip(upper=0)).groupby('월')['negative'].sum()
    scale=alt.Scale(domain=chart_domain(pd.concat([top['positive'],lo]),vertical=True))
    x=alt.X('월:O',scale=alt.Scale(domain=order),axis=alt.Axis(labelAngle=-35),title=None)
    base=alt.Chart(z).mark_bar().encode(x=x,y=alt.Y(f'{field}:Q',stack='zero',title=field_title(field),axis=alt.Axis(format=',.0f'),scale=scale),color=alt.Color('구분:N',scale=alt.Scale(domain=GROUPS,range=COLORS),legend=alt.Legend(orient='top'),title=None),order=alt.Order('순서:Q',sort='ascending'),tooltip=['월','구분','상태',alt.Tooltip(f'{field}:Q',format=',.0f')])
    labels=alt.Chart(total).mark_text(dy=-10,fontSize=12,fontWeight='bold',angle=315 if field=='공급가액' or len(order)>15 else 0,color=INK).encode(x=x,y=alt.Y('positive:Q',scale=scale,title=field_title(field)),text='라벨:N',tooltip=['월',alt.Tooltip(f'{field}:Q',format=',.0f')])
    display_chart((base+labels).properties(height=390,title='월별 수영복 판매 추이'))
    missing=frame.loc[frame['상태'].eq('미등록/불완전'),'월'].unique();partial=frame.loc[frame['상태'].eq('일부 수치 누락'),'월'].unique()
    if len(missing):st.caption('미등록·불완전 월은 공란: '+', '.join(missing))
    if len(partial):st.caption('수치 누락 월은 확보 실적만 표시: '+', '.join(partial))


def composition(frame,field,rank):
    z=frame.loc[frame[field].notna()].copy()
    if z.empty:return
    g=z.groupby('매장')[field];neg=g.min();tot=g.sum();z=z.loc[z['매장'].isin(tot.index[(tot>0)&(neg>=0)])].copy()
    if z.empty:st.info('구성비를 표시할 양수 판매 매장이 없습니다.');return
    z['비중']=z[field]/z['매장'].map(tot);z['라벨']=z['비중'].map(lambda v:f'{v:.1%}' if v>=.075 else '')
    z['순서']=z['구분'].map({g:i for i,g in enumerate(GROUPS)})
    order=[i for i in rank if i in set(z['매장'])]
    base=alt.Chart(z).encode(y=alt.Y('매장:N',sort=order,title=None,axis=alt.Axis(labelLimit=330)),x=alt.X('비중:Q',stack='zero',scale=alt.Scale(domain=[0,1]),axis=alt.Axis(format='.0%'),title='판매 구성비'),color=alt.Color('구분:N',scale=alt.Scale(domain=GROUPS,range=COLORS),title=None,legend=alt.Legend(orient='top')),order=alt.Order('순서:Q'),tooltip=['매장','구분',alt.Tooltip(f'{field}:Q',format=',.0f'),alt.Tooltip('비중:Q',format='.1%')])
    # Explicit segment centers for reliable label placement, independent of stack sort.
    z=z.sort_values(['매장','순서']);z['중앙']=z.groupby('매장')['비중'].cumsum()-z['비중']/2
    text=alt.Chart(z).mark_text(fontWeight='bold',color='white',fontSize=12).encode(y=alt.Y('매장:N',sort=order,title=None),x=alt.X('중앙:Q',scale=alt.Scale(domain=[0,1]),title='판매 구성비'),text='라벨:N')
    display_chart((base.mark_bar()+text).properties(height=max(180,len(order)*39),title='매장별 수영복 판매 구성'))
    st.caption('좁은 구간의 비중은 마우스를 올리면 확인할 수 있습니다. 음수 구성 또는 판매합계 0인 매장은 구성비에서 제외합니다.')


def heatmap(frame,field,rank,complete):
    if frame.empty:return
    groups=[g for g in GROUPS if g!='미분류' or frame['구분'].eq(g).any()]
    grid=pd.MultiIndex.from_product([rank,groups],names=['매장','구분']).to_frame(index=False)
    z=grid.merge(frame[['매장','구분',field]],on=['매장','구분'],how='left',validate='one_to_one',indicator=True)
    if complete:z.loc[z['_merge'].eq('left_only'),field]=0.
    z=z.drop(columns='_merge');z['라벨']=z[field].map(lambda v:fmt(v,field));maxv=max(float(z[field].abs().max()),1.) if z[field].notna().any() else 1.
    z['농도']=z[field].abs()/maxv;z['색']=z[field].map(lambda v:'#E5E9EF' if pd.isna(v) else '#FBE5E5' if v<0 else '#E7F0FC' if v/maxv<.18 else '#BFD7F5' if v/maxv<.4 else '#7BA9E1' if v/maxv<.65 else '#3978CF');z['글자색']=z[field].map(lambda v:'white' if pd.notna(v) and v/maxv>=.65 else INK)
    base=alt.Chart(z).encode(x=alt.X('구분:N',sort=groups,title=None,axis=alt.Axis(orient='top',labelAngle=0)),y=alt.Y('매장:N',sort=rank,title=None,axis=alt.Axis(labelLimit=320)),tooltip=['매장','구분',alt.Tooltip(f'{field}:Q',format=',.0f')]);rect=base.mark_rect(stroke='white',strokeWidth=2,cornerRadius=3).encode(color=alt.Color('색:N',scale=None,legend=None));text=base.mark_text(fontSize=12,fontWeight='bold').encode(text='라벨:N',color=alt.Color('글자색:N',scale=None,legend=None));display_chart((rect+text).properties(height=max(160,len(rank)*34),title='매장별·상품 구분별 실제 판매 실적'))
    st.caption('진한 파란색은 큰 실적, 연한 빨간색은 음수 실적, —는 미확인입니다. 금액 및 수량은 확보 실적 기준입니다.')


def winners(products,field):
    parts=[]
    for g in GROUPS[:4]:
        z=products.loc[products['구분'].eq(g)&products[field].gt(0)]
        if z.empty:continue
        r=z.sort_values(field,ascending=False).iloc[0];parts.append(f'<div style="flex:1 1 210px;border-left:4px solid {COLOR[g]};padding:11px 15px;background:#fff;border-radius:6px;min-width:0"><div style="color:{COLOR[g]};font-size:13px;font-weight:700">{g} BEST 1</div><div style="font-weight:700;font-size:15px;margin:7px 0;overflow-wrap:anywhere">{html.escape(str(r["상품"]))}</div><div style="font-size:19px;font-weight:750;color:{INK}">{fmt(r[field],field)}</div><div style="color:{MUTED};font-size:12px">{fmt(r["공급가액" if field=="수량" else "수량"],"공급가액" if field=="수량" else "수량")}</div></div>')
    if parts:st.markdown('<div style="display:flex;flex-wrap:wrap;gap:10px;">'+''.join(parts)+'</div>',unsafe_allow_html=True)


def products_chart(products,field,key):
    if products.empty:st.info('상품별 판매자료가 없습니다.');return
    winners(products,field)
    group=st.radio('인기 상품 구분',['전체',*GROUPS[:4]],horizontal=True,key=key+'_group')
    z=products.loc[products['구분'].eq(group)] if group!='전체' else products
    z=z.loc[z[field].notna()&z[field].gt(0)].sort_values(field,ascending=False).head(10).copy()
    if z.empty:st.info('선택 구분의 판매 상품이 없습니다.');return
    z['표시상품']=z['상품']
    dup=z['표시상품'].duplicated(False);z.loc[dup,'표시상품']=z.loc[dup,'상품']+' · '+z.loc[dup,'구분']+' ('+z.loc[dup,'모델']+')'
    # HTML bars keep long Korean names fully visible and readable without axis truncation.
    maxv=float(z[field].max());parts=[]
    for _,r in z.iterrows():
        g=r['구분'];other='공급가액' if field=='수량' else '수량';width=float(r[field])/maxv*100
        parts.append(f'<div style="padding:11px 0;border-bottom:1px solid #EDF1F5;"><div style="display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;justify-content:space-between;"><div style="font-size:14px;font-weight:650;color:{INK};overflow-wrap:anywhere;">{html.escape(str(r["표시상품"]))} <span style="font-size:11px;color:{COLOR[g]}">· {g}</span></div><div style="font-size:14px;font-weight:700;color:{INK};white-space:nowrap;">{fmt(r[field],field)} <span style="font-size:12px;color:{MUTED};font-weight:500;">/ {fmt(r[other],other)}</span></div></div><div style="height:16px;background:#F1F5F9;border-radius:4px;margin-top:8px;"><div style="width:{width:.5f}%;height:16px;background:{COLOR[g]};border-radius:4px;"></div></div></div>')
    st.markdown('<div style="background:#fff;border:1px solid #E1E7EF;border-radius:10px;padding:10px 20px;">'+''.join(parts)+'</div>',unsafe_allow_html=True)
    st.caption('모델번호 기준 상위 10개 · 색상·사이즈 합산 · 마스터에 등록된 상품 구분 그대로 사용 · 반품 차감')


def render(d,cfg,revision,cached_swimwear):
    st.caption('SWIMWEAR SALES  /  전체 매장 실적과 매장별 상품 판매 구성을 한눈에 확인합니다.')
    opts=store_options(d,cfg);s=d['sales'];mf=d['manifest']
    if s.empty or not opts:st.info('판매자료 또는 판매창고가 없습니다.');return
    spans=mf.loc[mf['자료'].eq('판매현황')&mf['상태'].eq('읽음'),['조회시작','조회종료']].apply(pd.to_datetime,errors='coerce').dropna()
    dates=s['거래일'].dropna();lo=min(dates.min(),spans['조회시작'].min()) if len(spans) else dates.min();hi=max(dates.max(),spans['조회종료'].max()) if len(spans) else dates.max()
    if pd.isna(lo) or pd.isna(hi):st.info('판매 조회기간을 확인할 수 없습니다.');return
    c=st.columns([2,1]);dr=c[0].date_input('조회기간',(max(lo,pd.Timestamp(hi.year,1,1)).date(),hi.date()),min_value=lo.date(),max_value=hi.date(),key='swimwear_period')
    unit=c[1].radio('그래프 기준',['판매수량','판매금액'],horizontal=True,key='swimwear_unit');field='수량' if unit=='판매수량' else '공급가액'
    with st.expander('매장 범위 및 집계 기준',expanded=False):
        stores=st.multiselect('포함할 판매창고',opts,default=opts,key='swimwear_stores')
        st.caption('외부 정상 판매 기준 · 본사/내부 반출 및 설정상 제외창고 제외 · 영종도 수피 공백 표기, 인스파이어 스플래쉬/스플래시 표기 통합 · 영종도 수피와 스플래시베이는 별도 집계. 실제 영업 매장 범위는 확인 필요.')
    if len(dr)!=2 or not stores:st.info('조회기간과 매장 범위를 선택하세요.');return
    with st.spinner('수영복 판매현황 계산 중…'):r=cached_swimwear(revision,str(dr[0]),str(dr[1]),tuple(stores),d,cfg)
    st.caption(f'{dr[0]} ~ {dr[1]} · 판매창고 {len(stores)}개 선택 · 수영복 대분류 · 공급가액(VAT 제외) · 반품 차감')
    if not r['complete'] or any(r['missing'].values()) or r['unresolved']:
        st.caption(f'자료 상태: {"일부 기간 누락 · 확보 실적" if not r["complete"] else "조회기간 등록 확인"} · 수량 누락 {r["missing"]["수량"]:,}행 · 금액 누락 {r["missing"]["공급가액"]:,}행 · 대분류 미확정 정상 판매 {r["unresolved"]:,}행(수영복 여부 미확정으로 제외)')
    st.subheader('01. 전체 매장 수영복 판매 Summary')
    flow(r['total'],r['categories'],r['complete'],r['missing'],'전체 매장 → 구매 대상별 판매 구성')
    yoy(r['total'],r['prior'],r['complete'],r['prior_complete'],r['missing'],r['prior_missing'],r['prior_period'])
    st.subheader('02. 어느 달에 많이 팔렸나요?')
    monthly(r['monthly'],field)
    st.subheader('03. 어느 매장이 많이 팔았나요?')
    rank=r['stores'].sort_values(field,ascending=False)['매장'].tolist()
    horizontal_bar(r['stores'],'매장',field,'매장별 '+unit,BLUE,'수량' if field=='수량' else '금액',top=None)
    if not r['complete'] or r['missing'][field]:
        st.caption('아래 구성비는 확보된 수치만의 잠정 비중이며 누락분은 포함되지 않습니다.')
    composition(r['store_groups'],field,rank)
    heatmap(r['store_groups'],field,rank,r['complete'])
    st.caption(f'전체 합계: {qty(r["total"]["수량"])} / {won(r["total"]["공급가액"])} · 선택 범위의 거래 기록이 있는 매장만 그래프에 표시')
    st.subheader('04. 전체 매장 인기 수영복')
    products_chart(r['products'],field,'swim_all')
    if r['unranked']:st.caption(f'모델/품목 식별 불가 {r["unranked"]:,}행은 전체 실적에는 포함하고 인기 상품 순위에서는 제외합니다.')
    st.divider();st.header('05. 매장별 상세 판매 분석')
    store=st.selectbox('상세 분석할 매장',rank+[v for v in stores if v not in rank],key='swim_store');v=r['detail'][store]
    flow(v['total'],v['categories'],r['complete'],v['missing'],store+' → 구매 대상별 판매 구성')
    yoy(v['total'],v['prior'],r['complete'],r['prior_complete'],v['missing'],v['prior_missing'],r['prior_period'])
    st.markdown('**월별 판매 흐름**');monthly(v['monthly'],field)
    st.markdown('**이 매장에서 가장 많이 판매된 상품**');products_chart(v['products'],field,'swim_store_detail')
    st.caption('미분류 수영복은 별도로 표시합니다. 남성/여성/아동 구분은 실제 구매자의 성별·나이가 아니라 상품마스터의 분류입니다. 판매창고의 실제 운영기간 및 매장별 판매 범위 차이는 별도 확인이 필요합니다.')
