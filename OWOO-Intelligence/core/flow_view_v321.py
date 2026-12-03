"""Streamlit view for supplier inventory flow dashboard."""
import html
import math
import pandas as pd
import altair as alt
import streamlit as st

BLUE = '#4F8FEA'
PALE = '#BFD7FF'
TEAL = '#49B3A8'
INK = '#24354B'
MUTED = '#64748B'
GOLD = '#F3B347'
RED = '#D65A5A'


def won(v):
    return '—' if pd.isna(v) else f'{v:,.0f}원'


def qty(v):
    return '—' if pd.isna(v) else f'{v:,.0f}개'


def pct(v):
    return '—' if pd.isna(v) else f'{v*100:,.1f}%'


def display_chart(c):
    st.altair_chart(
        c.configure_view(stroke=None)
        .configure_axis(labelColor=INK, titleColor=MUTED, labelFontSize=13, titleFontSize=13, gridColor='#E9EFF5', domain=False, tickColor='#D9E3F0')
        .configure_legend(labelColor=MUTED, titleColor=MUTED)
        .configure_title(color=INK, fontSize=17, anchor='start', fontWeight=700),
        use_container_width=True,
    )


def monthly_chart(frame, unit='수량'):
    z = frame.loc[frame['단위'].eq(unit)].copy()
    if z.empty:
        st.info('표시 가능한 자료가 없습니다.')
        return
    months=z['월'].unique().tolist()
    missing = z.loc[z['값'].isna(),'월'].unique().tolist()
    if missing: st.caption('미등록·불완전 월은 공란: '+', '.join(missing))
    z = z.loc[z['값'].notna()].copy()
    if z.empty: st.info('표시 가능한 월이 없습니다.'); return
    z['라벨'] = z['값'].map(qty if unit == '수량' else won)
    z['색상'] = z['구분'].map({'매입': PALE, '판매': BLUE})
    title = '월별 매입 · 판매 수량' if unit == '수량' else '월별 매입 · 판매 금액'
    y_title = '수량(개)' if unit == '수량' else '금액(원)'
    base = alt.Chart(z).encode(
        x=alt.X('월:O', title=None, scale=alt.Scale(domain=months), axis=alt.Axis(labelAngle=-35)),
        xOffset=alt.XOffset('구분:N', sort=['매입', '판매']),
        y=alt.Y('값:Q', title=y_title, axis=alt.Axis(format=',.0f'), scale=alt.Scale(domain=chart_domain(z['값'], vertical=True))),
        color=alt.Color('구분:N', scale=alt.Scale(domain=['매입', '판매'], range=[PALE, BLUE]), legend=alt.Legend(orient='top')),
        tooltip=['월', '구분', '상태', alt.Tooltip('값:Q', format=',.0f')],
    )
    bar = base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
    text = base.mark_text(dy=-9, fontSize=12, fontWeight='bold', angle=315 if unit=='금액' else 0).encode(text='라벨:N', color=alt.value(INK))
    display_chart((bar + text).properties(height=425, title=title))


def horizontal_bar(frame, key, field, title, color, unit='수량', top=12):
    if frame.empty or frame[field].notna().sum() == 0:
        st.info('표시 가능한 자료가 없습니다.')
        return
    z = frame.sort_values(field, ascending=False).copy()
    if top is not None: z=z.head(top)
    z=z.loc[z[field].notna()].copy()
    z[key] = z[key].fillna('미분류').replace('', '미분류')
    z['라벨'] = z[field].map(qty if unit == '수량' else won)
    order = z[key].tolist()
    base = alt.Chart(z).encode(
        y=alt.Y(f'{key}:N', sort=order, title=None, axis=alt.Axis(labelLimit=350, labelFontSize=13)),
        x=alt.X(f'{field}:Q', title='수량(개)' if unit == '수량' else '금액(원)', axis=alt.Axis(format=',.0f'), scale=alt.Scale(domain=chart_domain(z[field]))),
        tooltip=[key, alt.Tooltip(f'{field}:Q', format=',.0f')],
    )
    bar = base.mark_bar(color=color, cornerRadiusEnd=4)
    pos = base.transform_filter(alt.datum[field]>=0).mark_text(align='left', dx=5, color=INK, fontSize=13, fontWeight='bold').encode(text='라벨:N')
    neg = base.transform_filter(alt.datum[field]<0).mark_text(align='right', dx=-5, color=INK, fontSize=13, fontWeight='bold').encode(text='라벨:N')
    display_chart((bar + pos + neg).properties(height=max(170, len(z) * 37), title=title))
    if top is not None and len(frame)>top: st.caption(f'상위 {top}개 표시 · 총계는 전체 포함')


def item_compare_chart(items, unit='수량'):
    if items.empty:
        st.info('표시 가능한 품목이 없습니다.')
        return
    if unit == '수량':
        cols = ['매입수량', '판매수량', '재고수량']
        labels = {'매입수량': '매입', '판매수량': '판매', '재고수량': '재고'}
        formatter = qty
        title = '주요 품목 수량 비교'
        x_title = '수량(개)'
    else:
        cols = ['매입금액', '판매금액', '참고재고금액']
        labels = {'매입금액': '매입', '판매금액': '판매', '참고재고금액': '재고원가'}
        formatter = won
        title = '주요 품목 금액 비교'
        x_title = '금액(원)'
    z = items.copy().head(10)
    z = z.melt(id_vars=['품목','모델'], value_vars=cols, var_name='구분', value_name='값')
    z['구분'] = z['구분'].map(labels)
    z['라벨'] = z['값'].map(formatter)
    order = items.head(10)['품목'].tolist()
    base = alt.Chart(z).encode(
        y=alt.Y('품목:N', sort=order, title=None, axis=alt.Axis(labelLimit=350, labelFontSize=13)),
        yOffset=alt.YOffset('구분:N', sort=['매입', '판매', '재고', '재고원가']),
        x=alt.X('값:Q', title=x_title, axis=alt.Axis(format=',.0f'),scale=alt.Scale(domain=chart_domain(z['값']))),
        color=alt.Color('구분:N', scale=alt.Scale(domain=['매입', '판매', '재고', '재고원가'], range=[PALE, BLUE, TEAL, TEAL]), legend=alt.Legend(orient='top')),
        tooltip=['품목', '모델', '구분', alt.Tooltip('값:Q', format=',.0f')],
    )
    bar = base.mark_bar(cornerRadiusEnd=3)
    pos=base.transform_filter(alt.datum['값']>=0).mark_text(align='left',dx=5,fontSize=13,fontWeight='bold').encode(text='라벨:N',color=alt.value(INK))
    neg=base.transform_filter(alt.datum['값']<0).mark_text(align='right',dx=-5,fontSize=13,fontWeight='bold').encode(text='라벨:N',color=alt.value(INK))
    display_chart((bar + pos + neg).properties(height=max(260, len(order) * 78), title=title))


def render(d, config, revision, cached_flow):
    st.caption('거래처별 상품이 얼마나 매입되고, 어디서 판매되며, 현재 어디에 남아 있는지 한 화면에서 확인합니다.')
    p = d['purchase']
    manifest = d['manifest']
    if p.empty:
        st.info('매입자료가 없습니다.')
        return
    from .analysis_scope_v321 import analysis_scopes
    scopes = analysis_scopes(p,d['master'],config)
    partners = list(scopes)
    if not partners:
        st.info('거래처 자료가 없습니다.')
        return

    dates = pd.concat([d[k]['거래일'] for k in ('purchase', 'sales') if not d[k].empty], ignore_index=True).dropna()
    spans = manifest.loc[manifest['자료'].isin(['매입현황', '판매현황']) & manifest['상태'].eq('읽음'), ['조회시작', '조회종료']].apply(pd.to_datetime, errors='coerce').dropna()
    dates = pd.concat([dates, spans['조회시작'], spans['조회종료']], ignore_index=True).dropna()
    lo, hi = dates.min().date(), dates.max().date()
    sale_spans=manifest.loc[manifest['자료'].eq('판매현황')&manifest['상태'].eq('읽음'),'조회종료'];last_sales=pd.to_datetime(sale_spans,errors='coerce').max()
    if pd.isna(last_sales):last_sales=d['sales']['거래일'].max() if not d['sales'].empty else pd.Timestamp(hi)
    end = min(hi, last_sales.date())
    start = max(lo, pd.Timestamp(end.year, 1, 1).date())

    c = st.columns([1.3, 1.8, 0.8])
    partner = c[0].selectbox('거래처 / 통합상품 선택', partners, key='flow_partner_v32')
    dr = c[1].date_input('조회기간', (start, end), min_value=lo, max_value=hi, key='flow_period_v14')
    exclude = c[2].toggle('사탕 제외', value=True, key='flow_candy_v14')
    if len(dr) != 2:
        st.caption('시작일과 종료일을 모두 선택하세요.')
        return

    with st.spinner('거래처 흐름 데이터를 계산하는 중…'):
        r = cached_flow(revision, partner, str(dr[0]), str(dr[1]), exclude, d, config)

    t = r['totals']
    avg = r['averages']
    profit = r['profit']

    if not r['codes']:
        st.info('선택 거래처의 연결 가능한 상품이 없습니다.'); return
    st.caption(f'관련 품목 {r["codes"]:,}종 · 매출 VAT 포함 / 매입·원가 VAT 제외 · 재고 기준일 {pd.Timestamp(r["day"]).date() if pd.notna(r["day"]) else "미등록"}')
    if r.get('scope') and r['scope']['kind'] in ('product','internal_shared'):
        st.caption('통합 매입처: '+', '.join(r['scope']['partners'])+' · 공통 판매기록 한 번만 집계')
    elif r.get('scope') and r['scope']['kind']=='supplier' and r.get('excluded_purchase_amount'):
        st.caption(f'통합상품으로 별도 분석한 매입: {qty(r["excluded_purchase_qty"])} / {won(r["excluded_purchase_amount"])} (아래 실적에서 제외)')
    if r.get('decision_scope'):
        st.caption(f'공통 품목 포함: 아래 흐름은 관련 상품 전체 매입·판매·재고 기준입니다. 선택 업체 실제 매입 {qty(r["own_purchase_qty"])} / {won(r["own_purchase_amount"])}.')
    st.subheader('01. 상품과 돈의 흐름')
    hero_flow(r,partner,dr)
    if r.get('scope') and r['scope']['kind'] in ('product','internal_shared'):
        with st.expander('통합상품 매입처별 실제 매입 내역',expanded=False):
            st.dataframe(r['purchase_breakdown'].rename(columns={'수량':'매입수량','공급가액':'매입금액(VAT 제외)'}),hide_index=True,use_container_width=True)
    if r.get('vending',{}).get('codes'):
        v=r['vending'];st.markdown(f'**김해롯데 자판기 별도 집계** · 간주판매 {qty(v["qty"])} / {won(v["gross"])} · 일반 ERP 판매 {won(v["normal_gross"])}')
        st.caption('본사→김해롯데 순이동 × 김해 출고단가(VAT 포함). 다른 매장의 ERP 판매는 유지합니다. 자판기 공통 품목은 김해 재고가 혼재하므로 소진 전망에서 보수적으로 제외합니다.')
    st.subheader('02. 재고는 어디에 남아 있나요?')
    stock_distribution(r)
    st.subheader('03. 이 재고를 다 팔려면 얼마나 걸릴까요?')
    next_purchase_view(r)
    forecast_view(r)
    st.subheader('04. 월별 매입과 판매')
    monthly_chart(r['monthly'], '수량')
    monthly_chart(r['monthly'], '금액')
    st.subheader('05. 어느 매장에서 많이 팔렸나요?')
    st.markdown(f"**전체 판매 {qty(t['판매수량'])} · {won(t['판매금액'])}**")
    horizontal_bar(r['stores'], '창고명', '수량', '매장별 판매수량', BLUE, '수량', top=None)
    horizontal_bar(r['stores'], '창고명', '공급가액', '매장별 판매금액', BLUE, '금액', top=None)
    st.subheader('06. 주요 상품은 얼마나 팔렸나요?')
    items = r['models'].sort_values('매입수량', ascending=False)
    item_compare_chart(items, '수량')
    items = r['models'].sort_values('매입금액', ascending=False)
    item_compare_chart(items, '금액')
    st.caption('모델별 색상·사이즈 합산. 상품명은 사이즈 표기를 제거하고, 이름이 중복된 모델에는 모델번호를 표시합니다. 매입 상위 10개 · 판매 및 재고는 관련 상품 실적.')
    with st.expander('거래처별 실재고 및 데이터 검증', expanded=False):
        if not all(r['complete'].values()) or any(r['missing_values'].values()) or r['unlinked']:
            st.caption('일부 조회기간·거래수치·상품 연결 불완전: 확보 자료 기준 잠정 실적입니다.')
        physical=r.get('physical',pd.DataFrame())
        if not physical.empty:
            st.dataframe(physical,hide_index=True,use_container_width=True)
            st.caption('11/30 실사 확정 수량은 본사에만 적용. 일부 실사 상품의 나머지는 ERP 참고 수량이며 업체 미확정입니다.')
        if r.get('decision_scope'):
            st.caption('기초 거래처 미확인분 및 매장 귀속은 추정 대상입니다. 아래 계산은 선택한 기간 종료일에 재고 스냅샷이 있을 때만 가능합니다.')
            if st.checkbox('거래처별 판매·잔량 추정 상세 계산',key='decision_mixed_detail'):
                from .mixed_stock import build_mixed
                with st.spinner('추정 상세 계산 중…'):
                    mixed=build_mixed(d,config,partner,str(dr[0]),str(dr[1]),exclude)
                if mixed and 'error' not in mixed:
                    from .mixed_stock_view import render_mixed
                    render_mixed(mixed)
                elif mixed:st.caption(mixed['error'])
    with st.expander('본사 출고 이동 및 계산 기준'):

        horizontal_bar(r['moves'],'입고창고명','수량','본사에서 다른 창고로 이동한 수량','#89ABD6','수량',top=None)
        st.caption('일반 상품 이동은 판매가 아닙니다. 김해롯데 자판기만 순이동을 간주매출로 산정합니다. 판매금액 VAT 포함, 매입·재고원가·손익 비교 VAT 제외. 재고 원가는 기준일까지 관측된 정상 양수 매입 가중단가(공통상품은 관련 전체 매입처 기준)를 SKU별 적용한 참고값. 예상 매출은 재고 기준일까지 관측된 양수 판매 가중단가를 SKU별 적용. 판매원가는 기간 종료일까지의 참고 매입단가를 SKU별 적용합니다. 매입 및 판매는 반품 차감 집계. 재고는 업로드된 재고 파일의 창고 범위입니다.')


def chart_domain(series, vertical=False):
    z=series.dropna()
    if z.empty:return [0,1]
    hi=max(float(z.max()),0);lo=min(float(z.min()),0);span=max(hi-lo,1.)
    return [lo-(.15*span if lo<0 else 0),hi+(.24 if not vertical else .30)*span]


def hero_flow(r,partner,dr):
    """Question-led editorial flow, independent observations not a balancing ledger."""
    t=r['totals'];p=r['profit'];a=r['averages'];e=lambda x:html.escape(str(x))
    day=str(pd.Timestamp(r['day']).date()) if pd.notna(r['day']) else '미등록'
    opening=str(pd.Timestamp(r['start_day']).date()) if pd.notna(r['start_day']) else '미등록'
    partial=' · 일부 품목 미확인' if r['opening_missing'] else ''
    def block(step,question,big,sub,detail,color):
        return f'''<div style="flex:1;min-width:205px;padding:21px 16px 18px;border-top:5px solid {color};background:white;box-sizing:border-box">
        <div style="font-size:12px;letter-spacing:.08em;font-weight:750;color:{color}">{e(step)}</div><div style="font-size:18px;color:#24354B;font-weight:750;margin:8px 0 14px">{e(question)}</div>
        <div style="font-size:clamp(20px,2.2vw,30px);line-height:1.25;font-weight:800;color:#24354B;letter-spacing:-.045em">{e(big)}</div><div style="font-size:19px;font-weight:700;color:{color};margin:6px 0 12px">{e(sub)}</div><div style="font-size:13px;line-height:1.65;color:#52677E;white-space:pre-line">{e(detail)}</div></div>'''
    nodes=[block('01 / BUY','얼마나 샀나요?',qty(t['매입수량']),won(t['매입금액']),f'평균 매입단가 {won(a["평균매입단가"])}\n'+(f'선택 업체 {qty(r["own_purchase_qty"])} / {won(r["own_purchase_amount"])}' if r.get('decision_scope') else '조회기간 매입 실적'),'#527BAE'),block('02 / SELL','얼마나 팔았나요?',qty(t['판매수량']),won(t['판매금액']),f'평균 판매단가 {won(a["평균판매단가"])}\n추정 매출총이익 {won(p["추정실현이익"])}','#286DC6'),block('03 / STOCK','얼마나 남았나요?',qty(t['재고수량']),won(t['참고재고금액']),f'재고 기준일 {day}\n참고 재고원가 · 실시간 아님','#258B80')]
    f=r['forecast'];w=r['warehouses'];h=w.loc[w['창고명'].eq(r['hq']),'재고수량'];other=w.loc[~w['창고명'].eq(r['hq']),'재고수량']
    hq=qty(h.sum(min_count=1));other_qty=qty(other.sum(min_count=1))
    nodes[2]=block('03 / STOCK','어디에 얼마나 남았나요?',qty(t['재고수량']),won(t['참고재고금액']),f'본사 {hq} / 본사 외 {other_qty}\n기준일 {day} · 실사 우선 / ERP 참고 · 재고원가','#258B80')
    forecast_label=(f['months100'] or '36개월 내 미소진') if not f['curve'].empty else '판단 유보'
    forecast_sub=(f"90% 소진: {f['months90'] or '36개월 내 미도달'}") if not f['curve'].empty else '재고·판매 자료 확인 필요'
    forecast_detail=f"재고 기준일 {day}부터\n36개월 후 잔량 {qty(f['remaining'])} · 재고비중 기준" if not f['curve'].empty else '추정 불가'
    nodes.append(block('04 / FORECAST','다 팔려면 얼마나 걸릴까요?',forecast_label,forecast_sub,forecast_detail,'#8A6B34'))
    arrow='<div style="display:flex;align-items:center;color:#9AACBF;font-size:30px;font-weight:600;padding:0 7px" aria-hidden="true">→</div>'
    st.markdown(f'<div style="background:white;border:1px solid #E1E7EF;border-radius:12px;overflow:hidden;padding:16px 18px"><div style="font-size:14px;color:#64748B;margin-bottom:12px"><strong style="color:#24354B">{e(partner)}</strong>　{e(dr[0])} ~ {e(dr[1])}　|　기초 참고재고 <strong>{e(qty(t["기초수량"]))}</strong> ({e(opening+partial)})</div><div style="display:flex;flex-wrap:wrap;gap:0;align-items:stretch">{arrow.join(nodes)}</div></div>',unsafe_allow_html=True)
    st.caption('화살표는 업무 흐름을 나타냅니다. 기초재고·기타 반출·재고 기준일 차이 때문에 매입－판매가 전산재고와 반드시 같지는 않습니다. 기초는 시작일 이전/당일 스냅샷의 참고값입니다.')
    st.markdown('**판매로 얻은 이익과 남은 재고의 가치**')
    st.caption('손익 비교 · 모든 금액 VAT 제외')
    entries=[('판매금액',p['이익산정매출'],BLUE),('판매원가',p['추정판매원가'],PALE),('매출총이익',p['추정실현이익'],'#278D80'),('재고 예상매출',p['재고예상매출'],BLUE),('대응원가',p['예상매출대응원가'],PALE),('재고 예상이익',p['재고예상이익'],'#278D80')]
    z=pd.DataFrame(entries,columns=['항목','금액','색상']);z['라벨']=z['금액'].map(won)
    if z['금액'].notna().any():
        base=alt.Chart(z).encode(y=alt.Y('항목:N',sort=z['항목'].tolist(),title=None,axis=alt.Axis(labelLimit=220)),x=alt.X('금액:Q',title='금액(원)',axis=alt.Axis(format=',.0f'),scale=alt.Scale(domain=chart_domain(z['금액']))),tooltip=['항목',alt.Tooltip('금액:Q',format=',.0f')]);bars=base.mark_bar(cornerRadiusEnd=4).encode(color=alt.Color('색상:N',scale=None,legend=None));pos=base.transform_filter(alt.datum['금액']>=0).mark_text(align='left',dx=5,fontSize=14,fontWeight='bold',color=INK).encode(text='라벨:N');neg=base.transform_filter(alt.datum['금액']<0).mark_text(align='right',dx=-5,fontSize=14,fontWeight='bold',color=INK).encode(text='라벨:N');display_chart((bars+pos+neg).properties(height=265))
    st.caption(f"판매 이익 계산 가능 수량 {qty(p['판매원가적용수량'])} / {qty(p['판매원가대상수량'])}(절대수량) · 재고 예상이익 계산 가능 {qty(p['재고예상적용수량'])} / {qty(p['재고예상대상수량'])}(양수재고). 손익 그래프의 모든 금액은 VAT 제외이며 판매금액은 원가 산정 가능한 판매분만 포함합니다. 원가와 이익은 추정치이며 인건비 등 제외, 미확정 단가·수량은 제외. 재고 예상매출은 가격 유지 및 전량 판매 가정, 확정 수익 아님.")


def stock_distribution(r):
    w=r['warehouses'];t=r['totals'];day=str(pd.Timestamp(r['day']).date()) if pd.notna(r['day']) else '미등록'
    st.markdown(f"**전체 현재재고 {qty(t['재고수량'])}　|　참고 재고원가 {won(t['참고재고금액'])}**")
    st.caption(f'재고 기준일 {day} · 원본 전체 창고 범위 · 재고 미확인 {r["missing_snapshot"]:,}종 · 원가 미확정 절대수량 {qty(r["unknown_cost_qty"])}')
    if w.empty:st.info('재고 자료가 없습니다.');return
    h=w.loc[w['창고명'].eq(r['hq'])];others=w.loc[~w['창고명'].eq(r['hq'])]
    def summ(f,field):return f[field].sum(min_count=1) if not f.empty else np.nan
    hq=summ(h,'재고수량');oth=summ(others,'재고수량')
    st.markdown(f"**본사 {qty(hq)} · {won(summ(h,'참고재고금액'))}　 /　 본사 외 창고 {qty(oth)} · {won(summ(others,'참고재고금액'))}**")
    if pd.notna(hq) and pd.notna(oth) and min(hq,oth)>=0 and hq+oth>0:
        ratio=hq/(hq+oth)*100
        st.markdown(f'<div style="display:flex;height:38px;border-radius:5px;overflow:hidden;background:#EDF2F6"><div style="width:{ratio:.5f}%;background:#258B80"></div><div style="width:{100-ratio:.5f}%;background:#9DD8D0"></div></div><div style="display:flex;justify-content:space-between;margin:7px 0 16px;color:#24354B;font-size:14px;font-weight:700"><span>본사 {ratio:.1f}%</span><span>본사 외 {100-ratio:.1f}%</span></div>',unsafe_allow_html=True)
    st.caption('본사 외 창고에는 매장 및 기타 창고가 포함됩니다. 본사와 축을 분리해 작은 매장 재고도 쉽게 비교할 수 있습니다.')
    horizontal_bar(others,'창고명','재고수량','본사 외 창고별 재고수량',TEAL,'수량',top=None)
    horizontal_bar(others,'창고명','참고재고금액','본사 외 창고별 참고 재고원가',TEAL,'금액',top=None)


def forecast_view(r):
    f=r['forecast'];day=str(pd.Timestamp(r['day']).date()) if pd.notna(r['day']) else '미등록'
    if f['curve'].empty:st.info('소진 전망을 계산할 재고 또는 판매 이력이 충분하지 않습니다.');return
    all_text=f['months100'] or f'{f["horizon"]}개월 내 전량 소진 어려움'
    if r['missing_snapshot']:all_text+=' (확인 재고만)'
    ninety=f['months90'] or f'{f["horizon"]}개월 내 미도달'
    fast=f['fast100'] or f'{f["horizon"]}개월 내 미소진'
    st.markdown(f'<div style="background:white;border-left:5px solid #258B80;padding:18px 23px;border-radius:7px"><div style="color:#64748B;font-size:13px;font-weight:700">{html.escape(day)} 기준 · 전체 대분류 판매수요를 반영한 소진 전망</div><div style="font-size:clamp(21px,2.5vw,32px);font-weight:800;color:#24354B;margin:8px 0">{html.escape(all_text)}</div><div style="font-size:16px;color:#258B80;font-weight:700">90% 소진 예상: {html.escape(ninety)}　|　{f["horizon"]}개월 후 잔량: {html.escape(qty(f["remaining"]))}</div><div style="margin-top:12px;color:#52677E;font-size:14px">해당 분류 수요가 전부 선택 상품에 집중될 경우: {html.escape(fast)}</div></div>',unsafe_allow_html=True)
    st.caption(f"{f['basis']} · 본사 직접판매·내부 반출·설정 제외 창고 제외. 매장 범위는 본사 외 정상 판매 창고를 이용한 추정입니다. 양수 재고 {qty(f['positive'])} · 음수재고 {qty(f['negative'])} 제외 · 수요 미확정 {qty(f['unknown'])} · 관측수요 없음 {qty(f['no_demand'])}.")
    st.markdown('**같은 분류의 상품은 작년과 올해 얼마나 팔렸나요?**')
    cats=f['categories'].sort_values('선택재고',ascending=False)
    if not cats.empty:
        labels=['전체 관련 대분류']+cats['대분류'].tolist()
        selected=st.selectbox('판매수요 그래프 보기',labels,key='forecast_category_v16')
        z=f['comparison'] if selected==labels[0] else f['category_comparison'].loc[f['category_comparison']['대분류'].eq(selected)]
        z=z.copy();years=sorted(z['연도'].unique())
        if z['수량'].notna().any():
            z['라벨']=z['수량'].map(qty);base=alt.Chart(z).encode(x=alt.X('월:O',sort=list(range(1,13)),title='월',scale=alt.Scale(domain=list(range(1,13))),axis=alt.Axis(labelAngle=0)),xOffset='연도:N',y=alt.Y('수량:Q',title='판매수량(개)',axis=alt.Axis(format=',.0f'),scale=alt.Scale(domain=chart_domain(z['수량'],True))),color=alt.Color('연도:N',scale=alt.Scale(domain=years,range=[PALE,BLUE][:len(years)]),legend=alt.Legend(orient='top')),tooltip=['연도','월',alt.Tooltip('수량:Q',format=',.0f')]);display_chart((base.mark_bar(cornerRadiusEnd=3)+base.mark_text(dy=-8,fontSize=12,fontWeight='bold').encode(text='라벨:N',color=alt.value(INK))).properties(height=330,title='전 거래처 동종 상품의 매장 판매량 · 재고 기준일까지'))
        st.caption('거래처가 달라져도 같은 대분류이면 포함합니다. 재고가 남은 분류만 표시하며 미등록·수량 미확정 월은 공란입니다.')
        st.markdown('**분류별 소진 전망**')
        for _,row in cats.iterrows():
            name=html.escape(str(row['대분류']));end=html.escape(str(row['전량소진'] if pd.notna(row['전량소진']) else '36개월 내 미소진'));fast_end=html.escape(str(row['수요집중소진'] if pd.notna(row['수요집중소진']) else '36개월 내 미소진'))
            st.markdown(f'<div style="background:white;border:1px solid #E1E7EF;border-radius:7px;padding:12px 16px;margin:5px 0"><b>{name}</b>　선택 재고 <b>{qty(row["선택재고"])}</b> / 전체 {qty(row["전체재고"])}　·　비중 {pct(row["재고비중"])}<br><span style="color:#52677E;font-size:13px">연간 분류 판매수요 {qty(row["연간수요"])}　|　재고비중 기준 {end}　|　수요 집중 시 {fast_end}</span></div>',unsafe_allow_html=True)
    st.markdown('**향후 예상 잔존재고**')
    curve=f['curve'].copy();curve['순서']=range(len(curve));order=curve['월'].tolist()
    z=curve.melt(id_vars=['월','순서'],value_vars=['예상잔량','수요집중잔량'],var_name='시나리오',value_name='잔량');z['시나리오']=z['시나리오'].map({'예상잔량':'재고비중 기준','수요집중잔량':'수요 집중 시'});z['표시']=z['잔량'].map(qty)
    base=alt.Chart(z).encode(x=alt.X('월:O',sort=order,title=None,axis=alt.Axis(labelAngle=-45,labelOverlap=True)),y=alt.Y('잔량:Q',title='예상 남은 재고(개)',axis=alt.Axis(format=',.0f'),scale=alt.Scale(domain=chart_domain(z['잔량'],True))),color=alt.Color('시나리오:N',scale=alt.Scale(domain=['재고비중 기준','수요 집중 시'],range=['#258B80','#89ABD6']),legend=alt.Legend(orient='top')),tooltip=['월','시나리오',alt.Tooltip('잔량:Q',format=',.0f')]);line=base.mark_line(strokeWidth=3);points=base.transform_filter('(datum.순서 % 3 == 0)').mark_point(filled=True,size=48);labels=base.transform_filter('(datum.순서 % 3 == 0) && datum.시나리오 == "재고비중 기준"').mark_text(dy=-11,fontSize=12,fontWeight='bold').encode(text='표시:N',color=alt.value(INK));display_chart((line+points+labels).properties(height=370,title='대분류 수요 기반 재고 감소 시나리오'))
    st.caption('기준 전망: 대분류별 전체 양수재고 중 선택 상품의 비중만큼 매월 수요를 배정(기준일 비중 고정). 수요 집중 시: 분류 수요 전량을 선택 상품에 배정한 빠른 소진 시나리오. 신규 입고 없음, 본사에서 매장으로 공급 가능, 같은 분류 상품 간 대체 가능을 가정합니다. 사이즈·색상·브랜드별 선호 차이와 기준일 이후 실제 판매는 반영하지 않습니다.')


def next_purchase_view(r):
    z=r.get('guidance',pd.DataFrame())
    st.markdown('**내년에는 얼마나 더 매입해야 할까요?**')
    if z.empty or z['내년 추가 필요량'].notna().sum()==0:
        st.caption('연간 수요 또는 재고 자료가 부족하여 추가 필요량을 계산하지 않았습니다.');return
    year=pd.Timestamp(r['day']).year+1
    known=z.loc[z['내년 추가 필요량'].notna()]
    a,b,c=st.columns(3)
    a.metric(f'{year}년 예상수요',qty(known['내년 예상수요'].sum(min_count=1)))
    b.metric('연말 이월 전망',qty(known['연말 이월 전망'].sum(min_count=1)))
    c.metric('추가 필요량',qty(known['내년 추가 필요량'].sum(min_count=1)))
    if len(known)<len(z):st.caption(f'계산 가능한 {len(known)}개 분류 합계 · 미확정 {len(z)-len(known)}개 분류 제외')
    st.dataframe(z,hide_index=True,use_container_width=True,column_config={k:st.column_config.NumberColumn(format='%.0f') for k in z.columns if k!='대분류'})
    st.caption('관련 대분류 전체(모든 매입처) 수요 기준. 다른 거래처/통합상품 화면의 동일 대분류 추가 필요량과 합산하지 마세요. 과거 완전 조회월의 동월 평균, 기준일 이후 연말 예상 판매 차감, 내년 수요와 이월재고 차이의 양수 부분을 분류별 합산. 미확정 분류는 제외. 안전재고·발주잔량·납기·SKU별 수요는 미반영이며 특정 거래처 발주 확정량이 아닙니다.')
