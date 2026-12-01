from pathlib import Path
import os, json
import pandas as pd
import streamlit as st
from core.loader import ROOT, FOLDERS, signature, settings
from core.engine import prepare, purchase_prices, reconcile

st.set_page_config(page_title='OWOO Intelligence',page_icon='📊',layout='wide')
st.markdown('''<style>[data-testid="stMetric"]{border:1px solid #dce4ef;padding:14px;border-radius:3px;background:transparent}[data-testid="stMetricValue"]{color:#285c99} .block-container{padding-top:2rem} </style>''',unsafe_allow_html=True)
st.sidebar.title('OWOO Intelligence')
st.sidebar.caption('THEME TEAM · V0.1 FOUNDATION')
root=Path(os.environ.get('OWOO_DATA_DIR',str(ROOT/'data'))).expanduser().resolve()
config=settings();sig=signature(root)
@st.cache_data(show_spinner='원본 데이터 로딩 및 연결 중…',max_entries=2)
def cached(path,files,config_json):
    return prepare(path,json.loads(config_json))
if st.sidebar.button('데이터 다시 읽기',use_container_width=True):
    cached.clear();st.rerun()
menu=st.sidebar.radio('분석 메뉴',['종합현황','조달·판매 분석','상품·재고 조회','재고수불 검증','데이터 품질','설정 및 개발계획'])
st.sidebar.caption('기본 데이터: data/ · 원본 읽기 전용')
if not sig:
    st.title('OWOO Intelligence');st.warning('data 폴더에 원본 파일을 넣어주세요.');st.code('\n'.join(f'data/{x}/' for x in FOLDERS.values()));st.stop()
try:d=cached(str(root),sig,json.dumps(config,ensure_ascii=False,sort_keys=True))
except Exception as e:st.error(f'데이터 엔진 오류: {e}');st.stop()
issues=d['issues'];manifest=d['manifest'];p=d['purchase'];s=d['sales'];stock=d['stock'];m=d['master']

def show(x,key,limit=2000):
    if x.empty:st.info('조회 가능한 자료가 없습니다.');return
    st.caption(f'{len(x):,}행 · 화면에는 최대 {limit:,}행 표시, 다운로드는 전체')
    st.dataframe(x.head(limit),use_container_width=True,hide_index=True)
    # UTF-8 BOM for Excel; protect spreadsheets against formula injection in raw strings.
    def export(frame):
        x=frame.copy()
        for c in x.select_dtypes(include=['object','string']).columns:
            x[c]=x[c].map(lambda v:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v)
        return x.to_csv(index=False).encode('utf-8-sig')
    st.download_button('CSV 다운로드',export(x),file_name=f'{key}.csv',mime='text/csv',key=key)

def n(v):return f'{v:,.0f}' if pd.notna(v) else '—'
def amount(x,c='공급가액'):return x[c].sum(min_count=1) if c in x and not x.empty else float('nan')
def tx_filter(x,start,end,mode='전체'):
    if x.empty:return x
    z=x.loc[x['거래일'].between(pd.Timestamp(start),pd.Timestamp(end))]
    if mode=='외부':z=z[~z['내부거래']]
    if mode=='내부':z=z[z['내부거래']]
    return z

def grouped(x,cols):
    if x.empty:return pd.DataFrame()
    y=x.copy()
    for c in cols:y[c]=y[c].replace('', '미분류/공란')
    r=y.groupby(cols,as_index=False,dropna=False).agg(순수량=('수량',lambda s:s.sum(min_count=1)),공급가액=('공급가액',lambda s:s.sum(min_count=1)))
    valid=y[y['수량'].gt(0)&y['공급가액'].notna()];v=valid.groupby(cols,as_index=False,dropna=False).agg(양수수량=('수량','sum'),양수금액=('공급가액','sum'));v['참고단가']=v['양수금액']/v['양수수량'];return r.merge(v[cols+['참고단가']],on=cols,how='left',validate='one_to_one').sort_values('공급가액',ascending=False)

st.title(menu)
if not issues.empty and issues['상태'].eq('오류').any():st.warning('파일 오류 또는 기간 중복이 있습니다. 현재 표시값은 부분 자료일 수 있습니다. 데이터 품질 메뉴를 먼저 확인하세요.')
if menu in ['종합현황','조달·판매 분석']:
    dates=pd.concat([x['거래일'] for x in [p,s] if '거래일' in x],ignore_index=True) if any('거래일' in x for x in [p,s]) else pd.Series([],dtype='datetime64[ns]')
    if dates.dropna().empty:st.info('매입 또는 판매자료가 필요합니다.');st.stop()
    lo,hi=dates.min().date(),dates.max().date(); dr=st.date_input('조회기간',value=(lo,hi),min_value=lo,max_value=hi)
    if not isinstance(dr,(list,tuple)) or len(dr)!=2:st.stop()
    pp=tx_filter(p,*dr);ss=tx_filter(s,*dr)
    st.caption('공급가액(VAT 제외) · 전체 조달은 내부 입고 포함 · 외부 매출은 내부 반출 제외 · 미연결 포함')
    if menu=='종합현황':
        cols=st.columns(4);cols[0].metric('전체 조달액',n(amount(pp))+'원');cols[1].metric('외부 직접 매입',n(amount(pp[~pp['내부거래']]) if not pp.empty else float('nan'))+'원');cols[2].metric('외부 정상 매출',n(amount(ss[~ss['내부거래']]) if not ss.empty else float('nan'))+'원');cols[3].metric('내부 반출액',n(amount(ss[ss['내부거래']]) if not ss.empty else float('nan'))+'원')
        charts=[]
        for x in [pp,ss]:
            if not x.empty:
                q=x.assign(월=x['거래일'].dt.strftime('%Y-%m')).groupby(['월','거래유형'])['공급가액'].sum().unstack();charts.append(q)
        if charts:st.subheader('월별 조달 및 판매');st.bar_chart(pd.concat(charts,axis=1).sort_index()/100000000,y_label='억원')
        st.subheader('자료 현황');st.dataframe(manifest,use_container_width=True,hide_index=True)
    else:
        t1,t2,t3=st.tabs(['조달 경로 및 거래처','외부 판매 및 내부 반출','참고 원가 비교'])
        with t1:
            mode=st.radio('조달 범위',['전체','외부','내부'],horizontal=True,key='p_mode');x=tx_filter(p,*dr,mode)
            st.caption('외부 공급업체와 내부 조달처는 별도 유형으로 집계합니다.')
            show(grouped(x,['거래유형','거래처통합명']),'purchase_partners')
            if not x.empty and '대분류' in x:show(grouped(x,['거래유형','대분류']),'purchase_category')
            if not x.empty:
                a=x[x['연결품목코드'].ne('') & x['수량'].gt(0)].groupby('연결품목코드').agg(조달처수=('거래처통합명','nunique'),조달처=('거래처통합명',lambda z:' / '.join(sorted(set(z)-{''})))) .reset_index();st.subheader('복수 조달처 품목');show(a[a['조달처수'].gt(1)],'multi_supplier')
        with t2:
            mode=st.radio('판매 범위',['외부','내부','전체'],horizontal=True,key='s_mode');x=tx_filter(s,*dr,mode)
            st.caption('내부 반출가는 외부 정상 판매단가에 포함하지 않습니다. 참고단가는 양수 판매수량의 공급가액 가중평균입니다.')
            show(grouped(x,['거래유형','창고명']),'sales_warehouse')
            if not x.empty and '대분류' in x:show(grouped(x,['거래유형','대분류']),'sales_category')
        with t3:
            st.warning('양수 입고의 참고 가중평균단가입니다. 반품·이월 원가·매출원가 미반영. 검토행도 표시하며 정상 원가로 확정하지 않습니다.')
            show(purchase_prices(pp),'purchase_reference_prices')
            if not pp.empty:show(pp[pp['원가상태'].ne('비교상 특이사항 없음')],'cost_review')
elif menu=='상품·재고 조회':
    if m.empty:st.info('상품마스터 필요');st.stop()
    term=st.text_input('상품명 / 모델번호 / 품목코드 / 바코드 검색')
    z=m
    if term:
        mask=pd.Series(False,index=m.index)
        for c in ['품목명','모델번호','품목코드','바코드']:
            if c in m:mask|=m[c].astype(str).str.contains(term,case=False,regex=False,na=False)
        z=m[mask]
    show(z,'master_search')
    if not stock.empty:
        day=st.selectbox('재고 기준일',sorted(stock['기준일'].unique(),reverse=True),format_func=lambda v:pd.Timestamp(v).strftime('%Y-%m-%d'))
        x=stock[stock['기준일'].eq(day)];w=st.multiselect('창고 선택 (미선택 시 원본 전체 범위)',sorted(x['창고명'].unique()))
        if w:x=x[x['창고명'].isin(w)]
        if term:x=x[x['품목코드'].isin(z['품목코드'])]
        st.warning('전산 스냅샷 기준입니다. 부서 범위 미확정 및 음수재고 포함. 현재 실시간 재고가 아닙니다.')
        st.metric('순 전산재고',n(x['재고수량'].sum())+'개');st.bar_chart(x.groupby('창고명')['재고수량'].sum().sort_values(ascending=False));show(x[x['재고수량'].ne(0)],'stock_detail')
elif menu=='재고수불 검증':
    st.warning('잠정 계산입니다. 기초 기준일 당일 제외·기말 당일 포함 가정, HQ 매입 가정, 폐기 창고 미확인, 이관과 이동의 중복 가능성 및 미연결 거래가 존재합니다. 발주 확정에 사용하지 마세요.')
    exclude=st.multiselect('잠정 계산에서 제외할 창고',d['warehouses'],default=[x for x in config['excluded_warehouses'] if x in d['warehouses']]);cfg={**config,'excluded_warehouses':exclude}
    if st.button('잠정 수불 계산',type='primary'):
        r=reconcile(d,cfg);st.session_state['recon']=(sig,tuple(exclude),r)
    result=st.session_state.get('recon')
    if result is not None and result[:2]==(sig,tuple(exclude)):
        r=result[2]
        if not r.empty:
            st.dataframe(r.groupby(['시작','종료'],as_index=False)[['기초','조달','반출','이동입고','이동출고','자가사용','폐기','계산기말','기말','차이']].sum(),use_container_width=True,hide_index=True)
            show(r.loc[r['차이'].abs().gt(1e-6)].sort_values('차이',key=lambda x:x.abs(),ascending=False),'reconciliation')
        else:st.info('수불에 필요한 자료가 부족합니다.')
elif menu=='데이터 품질':
    st.subheader('파일 및 기간');show(manifest,'manifest');st.subheader('검증 경고');show(issues,'issues')
    summary=[]
    for k in ('purchase','sales','transfer','self_use','disposal'):
        x=d[k]
        if not x.empty:summary.append({'자료':FOLDERS[k],'행수':len(x),'고유 연결':int(x['연결품목코드'].ne('').sum()),'연결률(%)':round(x['연결품목코드'].ne('').mean()*100,3)})
    st.subheader('상품 연결률');st.dataframe(pd.DataFrame(summary),hide_index=True,use_container_width=True)
    k=st.selectbox('미연결 상세 자료',['purchase','sales','transfer','self_use','disposal'],format_func=lambda k:FOLDERS[k]);x=d[k]
    if not x.empty:show(x[x['연결품목코드'].eq('')],'unmatched')
    if not stock.empty:
        st.subheader('음수재고 상세');show(stock[stock['재고수량'].lt(0)],'negative_stock')
    st.subheader('입장객 원본 정규화');st.caption('매장명 매핑 확정 전에는 매출과 연결하지 않습니다. 0은 원본값 그대로 유지합니다.');show(d['visitors'],'visitors')
else:
    st.subheader('현재 설정 (읽기 전용)');st.json(config);st.caption('config/settings.json을 수정하면 다음 실행 시 반영됩니다.')
    st.subheader('인식 창고');st.dataframe(pd.DataFrame({'창고명':d['warehouses']}),hide_index=True)
    st.subheader('개발 계획');st.write('V0.2 거래처·상품·매장 분석 확대 → V0.3 판매속도·재고 → V0.4 발주·재배치 → V0.5 LSTM/사업계획 → V1.0 권한 및 배포')
    st.warning('V0.1에는 실시간 발주, 실제 로트 추적, 원가 확정, AI 예측 및 접근 권한 인증이 아직 없습니다. 사내 로컬 검증용입니다.')
