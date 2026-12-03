"""Supplier allocation view separate from observed, all-source stock flow."""
import pandas as pd
import streamlit as st
from .flow_view import qty,won,horizontal_bar,monthly_chart,TEAL,BLUE

def render_mixed(r):
    if r is None:return False
    st.subheader('01. 선택 거래처 실적과 전체 상품 수불 분리')
    if 'error' in r:st.warning(r['error']);return True
    z=r['checks'];q=r['rows'];partner=r['partner'];s=z.sum(numeric_only=True,min_count=1)
    st.caption(f"관련 {r['codes']}개 품목코드 · 복수조달/실사 관리 {r['shared']}개 · 기초 {r['start'].date()} / 기말 {r['end'].date()}")
    if not r['aligned']:st.warning('조회기간과 스냅샷 또는 창고 범위가 불일치합니다. 아래 수불은 참고값이며 정확한 잔량 검증은 보류합니다.')
    if not r['complete']:st.warning('과거 매입·판매·이동·자가사용·폐기 조회기간 일부 누락: 추정 판매/재고는 잠정값입니다. 기초 거래처 미확인분은 별도 관리합니다.')
    a,b,c,d=st.columns(4)
    a.metric('선택 거래처 실제 매입',qty(s['선택업체 매입']));b.metric('동일 품목 전체 매입',qty(s['전체 매입']));c.metric('관련 품목 외부판매 (전창고)',qty(s['전창고 외부 판매']));d.metric('관련 품목 ERP 기말 (전체)',qty(s['ERP 기말']))
    st.caption(f"매입금액(VAT 제외): 선택 업체 {won(s['선택업체 매입금액'])} / 동일 품목 전체 {won(s['전체 매입금액'])} · 전체 외부 매출(VAT 포함) {won(s['외부 판매금액'])}")
    st.caption('위 판매·재고는 선택 거래처만의 실적이 아닙니다. 다른 업체 매입 포함, 영업성과와 물류수불을 분리합니다.')
    with st.expander('전체 수불 검증 · 원 단위 아님, 수량 기준',expanded=True):
        labels=['기초 ERP','선택업체 매입','타업체 매입','외부 판매','범위밖 외부 판매','내부 판매','자가사용','폐기(창고 미확인)','범위외 순이동','계산 기말','ERP 기말','ERP 차이']
        st.dataframe(pd.DataFrame({'항목':labels,'수량':[s[x] for x in labels]}),hide_index=True,use_container_width=True)
        st.caption('수불표의 외부판매는 기말 재고 파일 창고 범위입니다. 범위밖 외부판매는 참고 표시(계산 기말에서 차감하지 않음). ERP 차이 = ERP 기말 − 계산 기말. 실사 보정은 판매로 간주하지 않습니다. 폐기 창고가 없으므로 전사 반출 가정으로 참고 집계합니다.')
    with st.expander('동일 품목 전체 월별 매입·판매 추이',expanded=False):
        st.caption('모든 공급처의 매입 및 동일 품목 외부 판매 · 금액 기준 매입 VAT 제외, 판매 VAT 포함')
        monthly_chart(r['monthly'],'수량');monthly_chart(r['monthly'],'금액')
    st.subheader('02. 거래처별 추정 판매 및 잔량')
    st.caption('최초 스냅샷의 기초재고 출처는 미확인. 이후 거래일순 매입·이동·판매를 재생하고 매장별 잔여재고 비례 배분. 정확히 실사된 본사 잔량에 가까워지도록 본사 출고 가중치를 조정한 추정 시나리오입니다. 미해결 보정은 별도 표시하며 판매로 배분하지 않습니다.')
    cols=['판매 추정수량','판매 추정금액','추정 판매원가','본사 순이동 추정','본사 기말','매장 기말 추정','본사 보정']
    # Incomplete amount must remain incomplete, never use a partial cost as a complete cost.
    agg=q.groupby('거래처')[cols].agg(lambda x:x.sum() if x.notna().all() else float('nan')).reset_index()
    agg['합산 추정잔량']=agg['본사 기말']+agg['매장 기말 추정'];own=agg.loc[agg['거래처'].eq(partner)]
    if len(own):
        r0=own.iloc[0];x,y,z1=st.columns(3);x.metric('선택 업체 추정 판매',qty(r0['판매 추정수량']));y.metric('본사 잔량 (실사/참고 혼합)',qty(r0['본사 기말']));z1.metric('매장 추정 잔량',qty(r0['매장 기말 추정']))
    st.dataframe(agg,hide_index=True,use_container_width=True,column_config={k:st.column_config.NumberColumn(format='%.0f') for k in cols+['합산 추정잔량']})
    horizontal_bar(agg,'거래처','판매 추정수량','거래처별 판매수량 추정',BLUE,'수량',top=None)
    horizontal_bar(agg,'거래처','본사 기말','거래처별 본사 기말재고 (실사/참고 혼합)',TEAL,'수량',top=None)
    st.caption('판매 추정은 조회기간 전창고 판매(내부 반출 제외) 기준입니다. 매장 잔량은 전산재고를 강제로 거래처에 할당하지 않은 추정값입니다. 거래처별 실제 판매율·실제 이익은 확정할 수 없습니다. 잔량 보정은 기준일 2026-11-30에만 적용합니다.')
    with st.expander('실사 근거 및 품목별 추정 내역',expanded=False):
        st.dataframe(r['checks'],hide_index=True,use_container_width=True)
        st.dataframe(q,hide_index=True,use_container_width=True)
        st.caption(r['pending'])
        if not r['corrections'].empty:
            st.markdown('**본사 실사 반영 전후 보정 내역 (판매 아님)**');st.dataframe(r['corrections'],hide_index=True,use_container_width=True)
        if not r['store_gaps'].empty:
            st.markdown('**매장별 전산과 추정 차이 (미해결)**');st.dataframe(r['store_gaps'],hide_index=True,use_container_width=True)
        st.download_button('품목·거래처별 추정 CSV',q.to_csv(index=False).encode('utf-8-sig'),'mixed_supplier_estimate.csv','text/csv')
    return True
