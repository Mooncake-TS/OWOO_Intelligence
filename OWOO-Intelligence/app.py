"""OWOO-THEME unified Streamlit entry point. Only the selected screen runs."""
from pathlib import Path
import runpy
import streamlit as st
from core.unified_navigation import GROUPS, screen_file
ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title='OWOO-THEME | 통합 대시보드', page_icon='📊', layout='wide', initial_sidebar_state='expanded')
with st.sidebar:
    st.markdown('## OWOO-THEME')
    st.caption('통합 운영 · INTELLIGENCE / MAGO · TEST v2.6.4')
    group = st.radio('분석 영역', list(GROUPS), key='unified_group')
    screen = st.radio('분석 메뉴', GROUPS[group], key='unified_screen_' + group)
    if st.button('공통 데이터 다시 읽기', key='unified_refresh', width='stretch'):
        st.cache_data.clear()
        st.cache_resource.clear()
        for key in ('planning_result','recon','forecast_params','supplier_fifo_params'):
            st.session_state.pop(key, None)
        st.rerun()
    st.divider()
if group == '고급 분석 · 이전 기능(시험)':
    st.warning('이전 INTELLIGENCE 코드에 남아 있던 기능입니다. 운영 메뉴와 계산 기준이 다를 수 있으며 실제 화면/결과 검증 전에는 업무 결정에 사용하지 마세요.')
runpy.run_path(str(ROOT / screen_file(group, screen)), init_globals={'SELECTED_SCREEN': screen}, run_name='owoo_selected_screen')
