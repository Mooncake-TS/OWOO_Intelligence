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
        .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor='#E9EFF5', domain=False, tickColor='#D9E3F0')
        .configure_legend(labelColor=MUTED, titleColor=MUTED)
        .configure_title(color=INK, fontSize=17, anchor='start', fontWeight=700),
        use_container_width=True,
    )


def metric_grid(items, cols=4):
    for i in range(0, len(items), cols):
        row = st.columns(cols)
        for col, item in zip(row, items[i:i+cols]):
            with col:
                st.metric(item['label'], item['value'], item.get('delta'))


def flow_summary_html(r, partner):
    t = r['totals']
    start_text = str(pd.Timestamp(r['start_day']).date()) if pd.notna(r['start_day']) else '기초 스냅샷 없음'
    now_text = str(pd.Timestamp(r['day']).date()) if pd.notna(r['day']) else '재고 스냅샷 없음'
    parts = [
        ('기초수량', qty(t['기초수량']), won(t['기초재고금액']), start_text, '#EDF3FF'),
        ('기간 매입', qty(t['매입수량']), won(t['매입금액']), '선택 기간 누계', '#EAF6FF'),
        ('기간 판매', qty(t['판매수량']), won(t['판매금액']), '정상 판매 누계', '#F4FAFF'),
        ('전산재고', qty(t['재고수량']), won(t['참고재고금액']), now_text, '#ECFBF7'),
    ]
    cards = []
    for i, (title, v1, v2, note, bg) in enumerate(parts):
        cards.append(
            f"<div style='flex:1;min-width:180px;background:{bg};border:1px solid #E1E7EF;border-radius:12px;padding:16px 18px;'>"
            f"<div style='font-size:12px;color:{MUTED};font-weight:700;letter-spacing:.03em'>{html.escape(title)}</div>"
            f"<div style='margin-top:8px;font-size:24px;color:{INK};font-weight:800'>{html.escape(v1)}</div>"
            f"<div style='margin-top:6px;font-size:14px;color:{INK};font-weight:650'>{html.escape(v2)}</div>"
            f"<div style='margin-top:8px;font-size:11px;color:{MUTED}'>{html.escape(note)}</div></div>"
        )
        if i < len(parts)-1:
            cards.append(f"<div style='display:flex;align-items:center;justify-content:center;min-width:36px;color:{MUTED};font-size:26px;font-weight:700'>→</div>")
    header = f"<div style='margin-bottom:10px;font-size:13px;color:{MUTED};font-weight:650'>{html.escape(str(partner))} 관련 상품 흐름 요약</div>"
    wrapper = "<div style='display:flex;gap:8px;flex-wrap:wrap;align-items:stretch'>" + ''.join(cards) + "</div>"
    st.markdown(header + wrapper, unsafe_allow_html=True)


def monthly_chart(frame, unit='수량'):
    z = frame.loc[frame['단위'].eq(unit)].copy()
    if z.empty:
        st.info('표시 가능한 자료가 없습니다.')
        return
    z['값'] = z['값'].fillna(0)
    z['라벨'] = z['값'].map(qty if unit == '수량' else won)
    z['색상'] = z['구분'].map({'매입': PALE, '판매': BLUE})
    title = '월별 매입 · 판매 수량' if unit == '수량' else '월별 매입 · 판매 금액'
    y_title = '수량(개)' if unit == '수량' else '금액(원)'
    base = alt.Chart(z).encode(
        x=alt.X('월:O', title=None, axis=alt.Axis(labelAngle=-35)),
        xOffset=alt.XOffset('구분:N', sort=['매입', '판매']),
        y=alt.Y('값:Q', title=y_title, axis=alt.Axis(format=',.0f')),
        color=alt.Color('구분:N', scale=alt.Scale(domain=['매입', '판매'], range=[PALE, BLUE]), legend=alt.Legend(orient='top')),
        tooltip=['월', '구분', '상태', alt.Tooltip('값:Q', format=',.0f')],
    )
    bar = base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
    text = base.mark_text(dy=-8, color=INK, fontSize=11).encode(text='라벨:N')
    display_chart((bar + text).properties(height=360, title=title))


def horizontal_bar(frame, key, field, title, color, unit='수량', top=12):
    if frame.empty or frame[field].notna().sum() == 0:
        st.info('표시 가능한 자료가 없습니다.')
        return
    z = frame.sort_values(field, ascending=False).head(top).copy()
    z[key] = z[key].fillna('미분류').replace('', '미분류')
    z['라벨'] = z[field].map(qty if unit == '수량' else won)
    order = z[key].tolist()
    base = alt.Chart(z).encode(
        y=alt.Y(f'{key}:N', sort=order, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X(f'{field}:Q', title='수량(개)' if unit == '수량' else '금액(원)', axis=alt.Axis(format=',.0f')),
        tooltip=[key, alt.Tooltip(f'{field}:Q', format=',.0f')],
    )
    bar = base.mark_bar(color=color, cornerRadiusEnd=4)
    text = base.mark_text(align='left', dx=4, color=INK, fontSize=11).encode(text='라벨:N')
    display_chart((bar + text).properties(height=max(260, len(z) * 34), title=title))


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
    z = z.melt(id_vars=['품목'], value_vars=cols, var_name='구분', value_name='값')
    z['구분'] = z['구분'].map(labels)
    z['라벨'] = z['값'].map(formatter)
    order = items.head(10)['품목'].tolist()
    base = alt.Chart(z).encode(
        y=alt.Y('품목:N', sort=order, title=None, axis=alt.Axis(labelLimit=280)),
        yOffset=alt.YOffset('구분:N', sort=['매입', '판매', '재고', '재고원가']),
        x=alt.X('값:Q', title=x_title, axis=alt.Axis(format=',.0f')),
        color=alt.Color('구분:N', scale=alt.Scale(domain=['매입', '판매', '재고', '재고원가'], range=[PALE, BLUE, TEAL, TEAL]), legend=alt.Legend(orient='top')),
        tooltip=['품목', '구분', alt.Tooltip('값:Q', format=',.0f')],
    )
    bar = base.mark_bar(cornerRadiusEnd=3)
    text = base.mark_text(align='left', dx=4, color=INK, fontSize=11).encode(text='라벨:N')
    display_chart((bar + text).properties(height=max(320, len(order) * 46), title=title))


def render(d, config, revision, cached_flow):
    st.caption('거래처별 상품이 얼마나 매입되고, 어디서 판매되며, 현재 어디에 남아 있는지 한 화면에서 확인합니다.')
    p = d['purchase']
    manifest = d['manifest']
    if p.empty:
        st.info('매입자료가 없습니다.')
        return
    partners = p.loc[p['거래처통합명'].ne(''), '거래처통합명'].value_counts().index.tolist()
    if not partners:
        st.info('거래처 자료가 없습니다.')
        return

    dates = pd.concat([d[k]['거래일'] for k in ('purchase', 'sales') if not d[k].empty], ignore_index=True).dropna()
    spans = manifest.loc[manifest['자료'].isin(['매입현황', '판매현황']) & manifest['상태'].eq('읽음'), ['조회시작', '조회종료']].apply(pd.to_datetime, errors='coerce').dropna()
    dates = pd.concat([dates, spans['조회시작'], spans['조회종료']], ignore_index=True).dropna()
    lo, hi = dates.min().date(), dates.max().date()
    last_sales = d['sales']['거래일'].max() if not d['sales'].empty else pd.Timestamp(hi)
    end = min(hi, last_sales.date())
    start = max(lo, pd.Timestamp(end.year, 1, 1).date())

    c = st.columns([1.3, 1.8, 0.8])
    partner = c[0].selectbox('거래처 선택', partners, key='flow_partner_v14')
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

    st.caption(f'선택 기간 매입 품목 {r["codes"]:,}종 · 정상 판매는 내부 반출 제외 · 금액은 공급가액(VAT 제외) · 재고는 최신 전산 스냅샷 기준')
    if not all(r['complete'].values()) or any(r['missing_values'].values()) or r['unlinked']:
        st.warning('일부 조회기간 또는 거래 수치·상품 연결이 불완전합니다. 확보 실적만 표시되며, 일부 값은 잠정치일 수 있습니다.')
    if r['shared']:
        st.caption('복수 거래처에서 함께 매입한 상품은 판매와 재고가 해당 거래처에만 귀속된 값이 아닙니다. 관련 상품 전체 흐름으로 해석하세요.')

    st.subheader('01. 핵심 요약')
    metric_grid([
        {'label': f'기초수량 ({pd.Timestamp(r["start_day"]).date() if pd.notna(r["start_day"]) else "기초 스냅샷 없음"})', 'value': qty(t['기초수량'])},
        {'label': '매입수량', 'value': qty(t['매입수량'])},
        {'label': '판매수량', 'value': qty(t['판매수량'])},
        {'label': f'전산재고 ({pd.Timestamp(r["day"]).date() if pd.notna(r["day"]) else "재고 스냅샷 없음"})', 'value': qty(t['재고수량'])},
    ], cols=4)
    metric_grid([
        {'label': '매입금액', 'value': won(t['매입금액'])},
        {'label': '판매금액', 'value': won(t['판매금액'])},
        {'label': '평균 매입단가', 'value': won(avg['평균매입단가'])},
        {'label': '평균 판매단가', 'value': won(avg['평균판매단가'])},
    ], cols=4)
    metric_grid([
        {'label': '추정 판매원가', 'value': won(profit['추정판매원가'])},
        {'label': '지금까지 추정 이익', 'value': won(profit['추정실현이익']), 'delta': pct(profit['실현이익률'])},
        {'label': '현재 재고원가', 'value': won(t['참고재고금액'])},
        {'label': '재고 예상매출', 'value': won(profit['재고예상매출'])},
    ], cols=4)
    metric_grid([
        {'label': '재고 예상이익', 'value': won(profit['재고예상이익'])},
    ], cols=1)
    st.caption('이익 관련 값은 평균 매입단가와 평균 판매단가를 이용한 추정치입니다. 실제 공급처별 원가·로트·할인·폐기·자가사용 반영 결과와는 차이가 있을 수 있습니다.')

    st.subheader('02. 상품 흐름 한눈에 보기')
    flow_summary_html(r, partner)

    st.subheader('03. 월별 수량 흐름')
    monthly_chart(r['monthly'], '수량')

    st.subheader('04. 월별 금액 흐름')
    monthly_chart(r['monthly'], '금액')

    st.subheader('05. 어느 매장에서 많이 팔렸나')
    horizontal_bar(r['stores'], '창고명', '수량', '매장별 판매수량', BLUE, '수량', top=15)
    horizontal_bar(r['stores'], '창고명', '공급가액', '매장별 판매금액', BLUE, '금액', top=15)

    st.subheader('06. 현재 재고는 어디에 남아 있나')
    if pd.notna(r['day']):
        st.caption(f'최신 전산재고 기준일: {pd.Timestamp(r["day"]).date()}')
    horizontal_bar(r['warehouses'], '창고명', '재고수량', '창고별 재고수량', TEAL, '수량', top=15)
    horizontal_bar(r['warehouses'], '창고명', '참고재고금액', '창고별 재고원가', TEAL, '금액', top=15)

    st.subheader('07. 주요 매입 품목은 얼마나 팔렸나')
    items = r['models'].sort_values('매입금액', ascending=False)
    item_compare_chart(items, '수량')
    item_compare_chart(items, '금액')
    st.caption('주요 품목은 모델번호 기준으로 묶었습니다. 색상/사이즈는 합산되며, 재고금액은 참고 재고원가 기준입니다.')
