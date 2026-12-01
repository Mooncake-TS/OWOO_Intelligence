"""Lightweight Altair dashboard. UI isolated from cached data computation."""
import html
import pandas as pd
import altair as alt
import streamlit as st
from .supplier_flow import build_flow

BLUE='#3978CF'; PALE='#A9C4E5'; TEAL='#4FA89F'; INK='#24354B'; MUTED='#64748B'

def number(v, money=False):
    if pd.isna(v):return '—'
    if not money:return f'{v:,.0f}개'
    if abs(v)>=1e8:return f'{v/1e8:,.2f}억 원'
    return f'{v/1e4:,.1f}만 원'

def display_chart(c):st.altair_chart(c.configure_view(stroke=None).configure_axis(labelColor=MUTED,titleColor=MUTED,gridColor='#E9EFF5',domain=False).configure_legend(labelColor=MUTED),use_container_width=True)

def top_bars(frame,key,field,color,unit,top=60):
    if frame.empty or frame[field].notna().sum()==0:st.info('표시 가능한 자료가 없습니다.');return
    z=frame.sort_values(field,ascending=False).head(top).copy(); z['표시값']=z[field]/(1e4 if unit=='금액' else 1)
    base=alt.Chart(z).encode(y=alt.Y(f'{key}:N',sort=z[key].tolist(),title=None,axis=alt.Axis(labelLimit=210)),x=alt.X('표시값:Q',title='만원' if unit=='금액' else '개'),tooltip=[key,alt.Tooltip('표시값:Q',title='만원' if unit=='금액' else '개',format=',.1f' if unit=='금액' else ',.0f')])
    chart=base.mark_bar(color=color,cornerRadiusEnd=3).properties(height=max(160,30*len(z)))
    display_chart(chart)
    if len(frame)>top:st.caption(f'상위 {top}개 표시 · 전체 합계는 상단 지표 참조')

def flow_diagram(result, partner):
    """Independent observed lanes, no conservation or fictitious lot attribution."""
    t=result['totals']; esc=lambda v:html.escape(str(v)); W=1000; H=345
    branches=[('기간 매입',t['매입수량'],PALE,'선택 거래처 실적'),('본사 → 창고 이동',result['moves']['수량'].sum(min_count=1) if not result['moves'].empty else (0 if result['complete']['transfer'] else float('nan')),'#89ABD6','관련 상품 · 기간 순이동'),('정상 판매',t['판매수량'],BLUE,'관련 상품 · 전체 매장'),('전산재고',t['재고수량'],TEAL,'관련 상품 · 최신 스냅샷')]
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="상품 흐름 개요" style="width:100%;height:auto;font-family:Arial,sans-serif">', '<rect x="8" y="130" width="215" height="82" rx="10" fill="#EAF2FE"/>',f'<text x="115" y="161" text-anchor="middle" font-size="15" fill="{INK}" font-weight="bold">{esc(partner[:24])}</text>',f'<text x="115" y="184" text-anchor="middle" font-size="12" fill="{MUTED}">관련 품목 {result["codes"]:,}종</text>']
    dests=[None,(result['moves'],'입고창고명','수량'),(result['stores'],'창고명','수량'),(result['warehouses'],'창고명','재고수량')]
    for i,(label,val,color,note) in enumerate(branches):
        y=8+i*83;cy=y+36
        if dests[i] is not None:
            frame,key,field=dests[i]; leaders=frame.dropna(subset=[field]).nlargest(3,field) if not frame.empty else frame
            if not leaders.empty:note=' / '.join(f'{str(row[key])[:16]} {number(row[field])}' for _,row in leaders.iterrows())
        parts.extend([f'<path d="M223 171 C310 171 302 {cy} 388 {cy}" fill="none" stroke="{color}" stroke-width="5" opacity=".70"/>',f'<rect x="388" y="{y}" width="603" height="75" rx="8" fill="#F6F8FB" stroke="#E1E7EF"/>',f'<rect x="388" y="{y}" width="5" height="75" rx="2" fill="{color}"/>',f'<text x="408" y="{y+25}" fill="{INK}" font-size="15" font-weight="bold">{label}</text>',f'<text x="408" y="{y+54}" fill="{MUTED}" font-size="12">{esc(note)}</text>',f'<text x="970" y="{y+28}" text-anchor="end" fill="{INK}" font-size="23" font-weight="bold">{number(val)}</text>'])
    parts.append('</svg>');st.markdown(''.join(parts),unsafe_allow_html=True)

def render(d,config,revision,cached_flow):
    st.caption('거래처별 상품의 매입 · 이동 · 판매 · 재고 흐름')
    p=d['purchase'];manifest=d['manifest']
    if p.empty:st.info('매입자료가 없습니다.');return
    partners=p.loc[p['거래처통합명'].ne(''),'거래처통합명'].value_counts().index.tolist()
    if not partners:st.info('거래처 자료가 없습니다.');return
    dates=pd.concat([d[k]['거래일'] for k in ('purchase','sales') if not d[k].empty],ignore_index=True).dropna()
    spans=manifest.loc[manifest['자료'].isin(['매입현황','판매현황'])&manifest['상태'].eq('읽음'),['조회시작','조회종료']].apply(pd.to_datetime,errors='coerce').dropna()
    dates=pd.concat([dates,spans['조회시작'],spans['조회종료']],ignore_index=True).dropna();lo,hi=dates.min().date(),dates.max().date()
    last_sales=d['sales']['거래일'].max() if not d['sales'].empty else pd.Timestamp(hi)
    end=min(hi,last_sales.date());start=max(lo,pd.Timestamp(end.year,1,1).date())
    c=st.columns([1.3,1.7,0.7]);partner=c[0].selectbox('거래처 선택',partners,key='flow_partner');dr=c[1].date_input('조회기간',(start,end),min_value=lo,max_value=hi,key='flow_period');exclude=c[2].toggle('사탕 제외',value=True,key='flow_candy')
    if len(dr)!=2:st.caption('종료일을 선택하세요.');return
    with st.spinner('거래처 상품 흐름 분석 중…'):r=cached_flow(revision,partner,str(dr[0]),str(dr[1]),exclude,d,config)
    t=r['totals'];st.caption(f'선택 기간 매입 품목 {r["codes"]:,}종 · 복수 관측 조달처 {r["shared"]:,}종 · 정상 판매는 내부 반출 제외 · 금액 VAT 제외')
    if not all(r['complete'].values()) or any(r['missing_values'].values()) or r['unlinked']:
        st.warning('일부 조회기간 또는 거래 수치·상품 연결이 불완전합니다. 확보 실적만 표시하며 미등록 월은 공란입니다.')
    if r['shared']:st.caption('복수 조달처 상품의 판매·재고는 관련 상품 전체 실적이며 선택 거래처만의 귀속이 아닙니다. 다른 거래처 화면과 합산하지 마세요.')
    if not r['codes']:st.info('선택 기간에 연결 가능한 매입 품목이 없습니다.');return
    c=st.columns(3)
    for col,label in zip(c,['매입','판매','재고']):
        with col:
            st.metric({'매입':'순매입 수량','판매':'관련 순판매 수량','재고':'관련 순 전산재고'}[label],number(t[label+'수량']))
            st.metric({'매입':'순매입 금액','판매':'관련 순판매 금액','재고':'참고 재고원가'}[label],number(t['참고재고금액' if label=='재고' else label+'금액'],True))
    day=r['day'];st.caption(f'재고 기준일: {pd.Timestamp(day).date() if pd.notna(day) else "미등록"} · 조회기간과 별개인 최신 스냅샷 · 실시간 아님 · 원본 창고 범위 미확정 · 원가 미확정 재고 {number(r["unknown_cost_qty"])}(절대수량), 스냅샷 미확인 {r["missing_snapshot"]}종')
    st.subheader('01. 월별 매입 · 판매')
    unit=st.radio('표시 단위',['수량','금액'],horizontal=True,key='flow_month_unit');z=r['monthly'].loc[r['monthly']['단위'].eq(unit)].copy();z['표시값']=z['값']/(1e4 if unit=='금액' else 1)
    ch=alt.Chart(z).mark_bar(cornerRadiusEnd=2).encode(x=alt.X('월:O',title=None,axis=alt.Axis(labelAngle=-35)),xOffset='구분:N',y=alt.Y('표시값:Q',title='만원' if unit=='금액' else '개'),color=alt.Color('구분:N',scale=alt.Scale(domain=['매입','판매'],range=[PALE,BLUE]),title=None),tooltip=['월','구분','상태',alt.Tooltip('표시값:Q',format=',.1f' if unit=='금액' else ',.0f')]).properties(height=285);display_chart(ch)
    st.subheader('02. 상품 흐름 한눈에 보기')
    flow_diagram(r,partner);st.caption('각 가지는 독립 관측값입니다. 매입분의 실제 로트 추적이나 매입 = 판매 + 재고 관계를 뜻하지 않습니다. 기초재고·기타 반출·이동 범위 차이가 존재합니다.')
    l,rr=st.columns(2)
    with l:
        st.subheader('03. 어디에서 많이 팔렸나')
        u=st.radio('매장별 판매 단위',['수량','금액'],horizontal=True,key='flow_store_unit');top_bars(r['stores'],'창고명','수량' if u=='수량' else '공급가액',BLUE,u)
        st.caption('정상 판매 창고 기준 · 본사 외부 판매 포함')
    with rr:
        st.subheader('04. 본사에서 어디로 이동했나')
        top_bars(r['moves'],'입고창고명','수량','#89ABD6','수량');st.caption(f'{r["hq"]} 출고 → 타 창고 순이동 기록 · 관련 상품 전체 · 판매와 별도')
    st.subheader('05. 재고는 어디에 남아 있나')
    l,rr=st.columns(2)
    with l:st.markdown('**창고별 재고수량**');top_bars(r['warehouses'],'창고명','재고수량',TEAL,'수량')
    with rr:st.markdown('**창고별 참고 재고원가**');top_bars(r['warehouses'],'창고명','참고재고금액',TEAL,'금액')
    st.caption('선택 거래처의 스냅샷 이전 양수 매입 중 원가 검토 대상 제외 가중단가 × 관련 상품 전산재고. 실제 회계 원가나 공급처별 잔량은 아님. 미확정 단가는 합계 제외.')
    st.subheader('06. 주요 매입 품목 TOP 10')
    unit=st.radio('품목 비교 단위',['수량','금액'],horizontal=True,key='flow_item_unit');cols=['매입수량','판매수량','재고수량'] if unit=='수량' else ['매입금액','판매금액','참고재고금액'];items=r['models'].sort_values(cols[0],ascending=False).head(10)
    if not items.empty:
        z=items.melt(id_vars=['품목','복수조달'],value_vars=cols,var_name='구분',value_name='값');z['표시값']=z['값']/(1e4 if unit=='금액' else 1)
        ch=alt.Chart(z).mark_bar(cornerRadiusEnd=2).encode(y=alt.Y('품목:N',sort=items['품목'].tolist(),title=None,axis=alt.Axis(labelLimit=260)),yOffset='구분:N',x=alt.X('표시값:Q',title='만원' if unit=='금액' else '개'),color=alt.Color('구분:N',scale=alt.Scale(domain=cols,range=[PALE,BLUE,TEAL]),title=None),tooltip=['품목','구분','복수조달',alt.Tooltip('표시값:Q',format=',.1f' if unit=='금액' else ',.0f')]).properties(height=max(180,len(items)*47));display_chart(ch)
    st.caption('모델번호 기준 · 색상/사이즈 합산 · 매입 기준 상위 10개 · 판매/재고는 관련 상품 실적 · 병렬 비교(합산하지 않음)')
