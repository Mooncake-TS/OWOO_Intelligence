from pathlib import Path
import os,json,logging,time
import pandas as pd
import numpy as np
import altair as alt
import streamlit as st
from core.loader import ROOT,FOLDERS,signature,settings,namekey
from core.engine import prepare,purchase_prices,reconcile
from core.analytics import coverage,monthly,supplier_codes,stock_check
from core.inventory_analytics import inventory_health,sellthrough
from core.planning import planning,purchase_review
from core.presentation import NAVIGATION,export_bytes

st.set_page_config(page_title='OWOO Intelligence',page_icon='📊',layout='wide')
BLUE='#3978CF'; PALE='#B8CCE6'; NAVY='#253B55'
st.markdown('''<style>
:root {
  --ow-bg: #F5F7FA; --ow-white: #FFFFFF; --ow-ink: #24354B;
  --ow-muted: #64748B; --ow-accent: #3978CF; --ow-border: #E1E7EF;
  --ow-tint: #EAF2FE;
}
.stApp { background:var(--ow-bg); color:var(--ow-ink); }
[data-testid="stHeader"] { background:var(--ow-bg); }
.block-container { max-width:1680px; padding:2.5rem 2.5rem 3rem; }
/* White navigation rail; native radio controls stay keyboard accessible. */
[data-testid="stSidebar"] { background:#FFFFFF; border-right:1px solid var(--ow-border); color:var(--ow-ink); }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { background:#FFFFFF; }
[data-testid="stSidebar"] :is(h1,h2,h3) { color:var(--ow-ink); }
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { color:var(--ow-muted); font-size:.76rem; font-weight:650; letter-spacing:.025em; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color:var(--ow-muted); }
[data-testid="stSidebar"] [role="radiogroup"] { gap:3px; }
[data-testid="stSidebar"] [role="radiogroup"] label { border:1px solid transparent; border-radius:7px; padding:.42rem .55rem; margin:0; transition:background .12s ease; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background:#F3F6FA; }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background:var(--ow-tint); border-color:#D8E7FA; }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p { color:#245DAD; font-weight:650; }
[data-testid="stSidebar"] [data-testid="stButton"] button { background:#FFFFFF; color:#33465D; border:1px solid #DCE4EE; border-radius:7px; }
.ow-brand { display:flex; align-items:center; gap:12px; padding:5px 1px 18px; border-bottom:1px solid var(--ow-border); margin-bottom:8px; }
.ow-brand-mark { display:grid; place-items:center; width:40px; height:40px; flex-shrink:0; background:#3978CF; color:#fff; border-radius:9px; font-size:15px; font-weight:750; letter-spacing:-.07em; }
.ow-brand-name { color:#24354B; font-size:1.1rem; line-height:1.15; font-weight:750; letter-spacing:-.035em; }
.ow-brand-sub { color:#64748B; font-size:.66rem; font-weight:550; letter-spacing:.09em; margin-top:5px; }
.ow-kicker { font-size:.74rem; font-weight:650; letter-spacing:.09em; color:#64748B; margin:0 0 -.45rem; text-transform:uppercase; }
/* Quiet card surfaces, no dark bands or heavy outlines. */
[data-testid="stMetric"] { background:#FFFFFF; border:1px solid var(--ow-border); padding:17px 19px 15px; border-radius:9px; min-height:112px; box-shadow:0 2px 5px rgba(36,53,75,.035); }
[data-testid="stMetricValue"] { color:#24354B; font-size:clamp(1.12rem,1.65vw,1.75rem); font-weight:700; letter-spacing:-.04em; font-variant-numeric:tabular-nums; }
[data-testid="stMetricLabel"] { color:#64748B; font-weight:500; }
[data-testid="stDataFrame"], [data-testid="stVegaLiteChart"] { background:#FFFFFF; border-radius:8px; }
[data-testid="stVegaLiteChart"] { border:1px solid var(--ow-border); padding:.7rem; }
[data-testid="stExpander"] details { background:#FFFFFF; border:1px solid var(--ow-border); border-radius:8px; }
[data-testid="stTabs"] [role="tablist"] { border-bottom-color:#DCE4EE; }
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button { border-radius:7px; }
[data-testid="stButton"] button[kind="secondary"], [data-testid="stDownloadButton"] button[kind="secondary"] { background:#FFFFFF; border-color:#DCE4EE; color:#33465D; }
[data-testid="stButton"] button[kind="primary"] { background:#3978CF; border-color:#3978CF; color:#FFFFFF; }
[data-testid="stMain"] :is(h1,h2,h3) { color:#24354B; letter-spacing:-.035em; }
[data-testid="stMain"] h1 { font-size:clamp(1.65rem,2.3vw,2.15rem); font-weight:720; }
[data-testid="stMain"] h2 { font-size:1.32rem; font-weight:650; }
[data-testid="stMain"] h3 { font-size:1.10rem; font-weight:650; }
[data-testid="stCaptionContainer"] { color:#64748B; }
hr { border-color:#E1E7EF; }
@media(max-width:768px) {
  .block-container { padding:2rem 1rem 2rem; }
  [data-testid="stMetric"] { min-height:85px; padding:12px; }
  [data-testid="stMetricValue"] { font-size:1.15rem; }
  [data-testid="stVegaLiteChart"] { padding:.35rem; }
}
</style>''',unsafe_allow_html=True)
st.sidebar.markdown('''<div class="ow-brand"><div class="ow-brand-mark">OW</div><div><div class="ow-brand-name">OWOO Intelligence</div><div class="ow-brand-sub">THEME TEAM / V1.2</div></div></div>''',unsafe_allow_html=True)
section='재고 분석'
menu=st.sidebar.radio('분석 메뉴',['재고율 분석'],key='nav_inventory_v12')
root=Path(os.environ.get('OWOO_DATA_DIR',str(ROOT/'data'))).expanduser().resolve()
st.markdown(f'<div class="ow-kicker">OWOO / {section}</div>',unsafe_allow_html=True)
st.title(menu)
try:
    config=settings();sig=signature(root)
except Exception:
    logging.exception('OWOO settings/signature error');st.error('설정 또는 데이터 폴더 접근 오류입니다. config/settings.json 및 파일 권한을 확인하세요.');st.stop()
revision=(str(root),sig,json.dumps(config,ensure_ascii=False,sort_keys=True))
# One shared, read-only dataset per revision. Page code must never mutate this object.
@st.cache_resource(show_spinner=False,max_entries=1)
def cached(path,files,config_json):
    # No Streamlit UI or external DeltaGenerator inside the shared cache.
    # Cached UI messages may be replayed on subsequent script runs.
    started=time.monotonic();logging.info('OWOO data preparation started: %d files',len(files))
    def log_progress(value,label):
        logging.info('OWOO data preparation %.0f%%: %s',value*100,label)
    result=prepare(path,json.loads(config_json),progress=log_progress)
    logging.info('OWOO data preparation complete: %.1fs',time.monotonic()-started)
    return result
@st.cache_data(show_spinner=False,max_entries=3)
def calc_cached(revision,method,args,_data):
    if method=='supplier_fifo':
        from core.supplier_inventory import fifo
        return fifo(_data,*args)
    if method=='health':return inventory_health(_data,*args)
    if method=='sellthrough':return sellthrough(_data,*args)
    if method=='review':return purchase_review(_data,*args)
    if method=='reconcile':return reconcile(_data,args[0])
    raise ValueError('unknown calculation')
@st.cache_data(show_spinner=False,max_entries=2)
def forecast_cached(series,year,cut):
    from models.forecast import business_plan
    return business_plan(series,year,cut)
if st.sidebar.button('데이터 다시 읽기',use_container_width=True):
    cached.clear();calc_cached.clear();forecast_cached.clear()
    for key in ('planning_result','recon','forecast_params','supplier_fifo_params'):st.session_state.pop(key,None)
    st.rerun()
st.sidebar.caption('원본 읽기 전용 · 내부 조달/반출 분리')
if not sig:st.warning('data 폴더에 원본 파일을 넣어주세요.');st.code('\n'.join(f'data/{x}/' for x in FOLDERS.values()));st.stop()
try:
    # The spinner belongs only to the current script run, not the data cache.
    with st.spinner('분석 데이터 준비 중…'):
        d=cached(*revision)
except Exception as exc:
    logging.exception('OWOO data engine failed')
    st.error('데이터 엔진 오류입니다. 데이터 다시 읽기를 시도하고, 문제가 지속되면 관리자에게 실행 로그를 전달해 주세요.')
    st.caption(f'오류 유형: {type(exc).__name__} · 상세 내용은 서버 로그에 기록됩니다.')
    st.stop()
issues=d['issues'];manifest=d['manifest'];p=d['purchase'];s=d['sales'];stock=d['stock'];m=d['master']
with st.sidebar.expander('데이터 기준 및 상태',expanded=False):
    for label,frame,col in [('매입',p,'거래일'),('판매',s,'거래일'),('재고',stock,'기준일')]:
        last=frame[col].max() if col in frame and not frame.empty else pd.NaT
        st.caption(f'{label}: {pd.Timestamp(last).date() if pd.notna(last) else "미등록"}')
    st.caption(f'원본 {len(sig):,}개 · 검증 경고 {len(issues):,}건')
if not issues.empty and issues['상태'].eq('오류').any():st.warning('파일 오류 또는 기간 중복이 있습니다. 서버 로그 및 원본 파일을 확인하세요. 현재 결과는 부분 자료일 수 있습니다.')
if m.empty and menu not in ('데이터 품질','설정 및 개발계획'):
    st.error('상품마스터가 없거나 읽을 수 없어 분석을 중단했습니다. 원본 파일을 확인하세요.');st.stop()

def n(v):return f'{v:,.0f}' if pd.notna(v) else '—'
def money(v):return f'{v/1e8:,.2f}억 원' if pd.notna(v) else '—'
def amount(x,c='공급가액'):return x[c].sum(min_count=1) if c in x and not x.empty else np.nan
def tx(x,a,b):return x[x['거래일'].between(pd.Timestamp(a),pd.Timestamp(b))] if not x.empty else x
def external(x):return x[~x['내부거래']] if not x.empty else x
def internal(x):return x[x['내부거래']] if not x.empty else x
def subfilter(x,col,val):return x[x[col].eq(val)] if val!='전체' and col in x else x
def codefilter(x,codes):return x[x['연결품목코드'].isin(codes)] if '연결품목코드' in x else x.iloc[:0]
def group(x,cols,field='공급가액'):
    if x.empty:return pd.DataFrame(columns=cols+[field])
    z=x[cols+[field]].copy();z[cols]=z[cols].replace('', '미분류/공란');return z.groupby(cols,as_index=False,dropna=False)[field].sum(min_count=1).sort_values(field,ascending=False)

def show(x,key,limit=2000):
    if x.empty:st.info('조회 가능한 자료가 없습니다.');return
    # Display only a bounded page. Export the entire current filtered table on request.
    size=100;page=1
    if len(x)>100:
        left,right=st.columns(2);size=left.selectbox('화면 표시 행수',[100,500,2000],index=0,key=key+'_size')
        pages=max(1,int(np.ceil(len(x)/size)))
        if pages>1:page=right.number_input('페이지',min_value=1,max_value=pages,value=1,key=key+'_page_'+str(pages))
    pages=max(1,int(np.ceil(len(x)/size)))
    page=min(int(page),pages);first=(page-1)*size
    st.caption(f'{len(x):,}행 · {first+1:,}–{min(first+size,len(x)):,}행 표시 / 다운로드는 전체 필터 결과')
    formats={c:st.column_config.NumberColumn(format='localized') for c in x.select_dtypes(include='number').columns}
    st.dataframe(x.iloc[first:first+size],use_container_width=True,hide_index=True,column_config=formats)
    a,b=st.columns([1,2]);fmt=a.selectbox('다운로드 형식',['csv','xlsx'],format_func=str.upper,key=key+'_format')
    if b.button('파일 준비',key=key+'_prepare'):
        try:
            with st.spinner('다운로드 파일 생성 중…'):payload=export_bytes(x,fmt)
            st.download_button(f'{fmt.upper()} 다운로드',payload,file_name=f'{key}.{fmt}',mime='text/csv' if fmt=='csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key=key+'_download',on_click='ignore')
        except Exception as exc:
            logging.exception('OWOO export failed');st.error(f'파일 생성 실패: {exc}')

def bar(x,cat,field='공급가액',top=12):
    if x.empty:return
    z=x.head(top).copy();z['표시값']=z[field]/1e8 if field=='공급가액' else z[field]
    st.altair_chart(alt.Chart(z).mark_bar(color=BLUE).encode(y=alt.Y(f'{cat}:N',sort='-x',title=None),x=alt.X('표시값:Q',title='억원' if field=='공급가액' else '수량'),tooltip=[cat,alt.Tooltip('표시값:Q',format=',.2f')]).properties(height=max(180,min(350,28*len(z)))),use_container_width=True)

def trend(x,kind,a,b,title):
    st.markdown('**'+title+'**');z=monthly(x,manifest,kind,a,b,blocked=('purchase' if kind=='매입현황' else 'sales') in d['blocked']);z['억원']=z['금액']/1e8
    st.altair_chart(alt.Chart(z).mark_bar(color=BLUE).encode(x=alt.X('월:O',title=None,axis=alt.Axis(labelAngle=-45)),y=alt.Y('억원:Q',title='억원'),tooltip=['월','상태',alt.Tooltip('억원:Q',format=',.2f')]).properties(height=250),use_container_width=True)
    miss=z.loc[z['상태'].eq('자료 미등록/불완전'),'월'].tolist();partial=z.loc[z['상태'].eq('금액/수량 누락 · 잠정'),'월'].tolist()
    if miss:st.caption('미등록/불완전 월 (그래프 공란): '+', '.join(miss))
    if partial:st.caption('일부 수치 누락 · 관측금액만 표시: '+', '.join(partial))

def stock_at(codes=None):
    if stock.empty:return stock,None
    day=st.selectbox('재고 기준일',sorted(stock['기준일'].unique(),reverse=True),format_func=lambda v:str(pd.Timestamp(v).date()))
    z=stock[stock['기준일'].eq(day)]
    if codes is not None:z=z[z['품목코드'].isin(codes)]
    return z,day

def snapshot_note(day):
    if day is not None:st.caption(f'재고 기준일 {pd.Timestamp(day).date()} · 원본 창고 범위(부서 미확정) · 음수재고 포함 · 실시간 재고 아님')

def choose_period():
    parts=[x['거래일'] for x in (p,s) if '거래일' in x];dates=pd.concat(parts,ignore_index=True).dropna() if parts else pd.Series(dtype='datetime64[ns]')
    spans=manifest.loc[manifest['자료'].isin(['매입현황','판매현황']) & manifest['상태'].eq('읽음'),['조회시작','조회종료']].apply(pd.to_datetime,errors='coerce').dropna()
    dates=pd.concat([dates,spans['조회시작'],spans['조회종료']],ignore_index=True).dropna()
    if dates.empty:st.warning('거래자료 없음');st.stop()
    lo,hi=dates.min().date(),dates.max().date();years=list(range(hi.year,lo.year-1,-1))
    c=st.columns([1,1,2]);yr=c[0].selectbox('분석연도',years+['전체']);period=c[1].selectbox('기간',['공통 실적 기간','전체 기간','1~6월','7~8월','9~12월','직접 지정'] if yr!='전체' else ['전체 기간','직접 지정'])
    if yr=='전체':a,b=lo,hi
    else:
        mm={'1~6월':(1,6),'7~8월':(7,8),'9~12월':(9,12)}.get(period,(1,12));a=max(lo,pd.Timestamp(yr,mm[0],1).date());b=min(hi,(pd.Timestamp(yr,mm[1],1)+pd.offsets.MonthEnd(0)).date())
    if period=='공통 실적 기간':
        complete=[q for q in pd.period_range(a,b,freq='M') if not {'purchase','sales'} & d['blocked'] and coverage(manifest,'매입현황',q.start_time,q.end_time.normalize()) and coverage(manifest,'판매현황',q.start_time,q.end_time.normalize())]
        if complete:b=min(b,complete[-1].end_time.date())
        else:st.warning('공통으로 완전 조회된 월이 없습니다. 전체 기간 또는 직접 지정을 선택하세요.');st.stop()
    if a>b:st.info('선택한 기간의 자료가 없습니다.');st.stop()
    if period=='직접 지정':
        dr=c[2].date_input('조회기간',(a,b),min_value=lo,max_value=hi)
        if len(dr)!=2:st.stop()
        a,b=dr
    else:c[2].caption(f'조회기간: {a} ~ {b}')
    return a,b

if menu=='재고율 분석':
    from core.supplier_inventory import summary,monthly_qty,item_detail,qty,ratio,candy_codes,quantity_filter,DAYS,cohort_table
    st.caption('거래처별 매입 상품의 판매성과 · 수량 기준 · 사탕 및 내부 반출 제외')
    a,b=choose_period();a,b=pd.Timestamp(a),pd.Timestamp(b)
    f1,f2=st.columns(2);cat=f1.selectbox('대분류',['전체']+sorted(set(m['대분류'])-{'','전체'}));sub=f2.selectbox('소분류',['전체']+sorted(set(subfilter(m,'대분류',cat)['소분류'])-{'','전체','사탕'}))
    pp,ss,sets,table=summary(d,a,b,cat,sub)
    pc='purchase' not in d['blocked'] and coverage(manifest,'매입현황',a,b);sc='sales' not in d['blocked'] and coverage(manifest,'판매현황',a,b)
    ptotal=qty(pp) if pc or not pp.empty else np.nan;stotal=qty(ss) if sc or not ss.empty else np.nan
    known=pc and sc and (pp.empty or pp['수량'].notna().all()) and (ss.empty or ss['수량'].notna().all())
    def pct(v):return f'{v:,.1f}%' if pd.notna(v) else '—'
    def chart_qty(x,y,cumulative=False):
        z=monthly_qty(d,x,y,a,b);field='누적수량' if cumulative else '수량'
        base=alt.Chart(z).encode(x=alt.X('월:O',title=None,axis=alt.Axis(labelAngle=-35)),y=alt.Y(f'{field}:Q',title='수량 (개)'),color=alt.Color('구분:N',scale=alt.Scale(domain=['매입','판매'],range=[PALE,BLUE]),title=None),tooltip=['월','구분','상태',alt.Tooltip(f'{field}:Q',format=',.0f')])
        chart=base.mark_line(point=True) if cumulative else base.mark_bar().encode(xOffset='구분:N')
        st.altair_chart(chart.properties(height=250),use_container_width=True)
        gaps=z.loc[z['상태'].ne('완전 조회'),['월','구분','상태']]
        if not gaps.empty:st.caption('미등록/불완전 월은 공란, 수량 누락은 잠정 관측치입니다. 누적은 최초 공란 이후 미산출.');st.dataframe(gaps,hide_index=True,use_container_width=True)
    st.subheader('01. 종합 매입·판매 현황')
    c=st.columns(4);c[0].metric('총 순조달수량',n(ptotal)+'개');c[1].metric('총 정상 순판매수량',n(stotal)+'개');c[2].metric('기간 판매/매입',pct(ratio(stotal,ptotal)) if known else '—');c[3].metric('매입·판매 차이',n(ptotal-stotal)+'개' if known else '—')
    st.caption('순수량은 반품 포함. 내부 조달 포함, 내부 반출 제외. 판매/매입은 기초재고를 포함할 수 있어 100%를 넘을 수 있으며 매입·판매 차이는 실제 재고가 아닙니다.')
    if not known:st.warning('선택 기간에 미등록 자료 또는 수량 공란이 있어 확보된 수량만 표시하며 비율은 산출하지 않습니다.')
    chart_qty(pp,ss)
    st.subheader('02. 거래처별 매입 및 판매성과')
    st.caption('단독 관측 조달처 상품의 관련 판매만 해당 거래처에 표시합니다. 복수 조달처 상품 판매는 공통 행으로 한 번만 집계하며 실제 매입 로트 귀속은 아닙니다.')
    if not table.empty:
        chart=table.head(20).melt(id_vars='거래처',value_vars=['순조달수량','관련 순판매 (중복 제거)'],var_name='구분',value_name='수량')
        st.altair_chart(alt.Chart(chart).mark_bar().encode(y=alt.Y('거래처:N',sort=table.head(20)['거래처'].tolist(),title=None),yOffset='구분:N',x=alt.X('수량:Q',title='수량 (개)'),color=alt.Color('구분:N',scale=alt.Scale(domain=['순조달수량','관련 순판매 (중복 제거)'],range=[PALE,BLUE]),title=None),tooltip=['거래처','구분',alt.Tooltip('수량:Q',format=',.0f')]).properties(height=max(180,27*len(table.head(20)))),use_container_width=True)
        show(table,'supplier_quantity_summary')
    st.subheader('03. 거래처 상세 분석')
    partners=sorted(set(pp['거래처통합명'])-{''}) if not pp.empty else []
    if not partners:st.info('해당 기간에 조회할 거래처가 없습니다.');st.stop()
    partner=st.selectbox('거래처 선택',partners,key='inv_partner')
    x,y,items=item_detail(d,pp,ss,sets,partner)
    codes=set(x['연결품목코드'])-{''};shared={c for c in codes if len(sets.get(c,()))>1};exclusive=codes-shared
    y_single=y.loc[y['연결품목코드'].isin(exclusive)] if not y.empty else y
    x_single=x.loc[x['연결품목코드'].isin(exclusive)]
    comparable=known and not shared and x['연결품목코드'].ne('').all() and (y.empty or y['수량'].notna().all())
    c=st.columns(4);c[0].metric('거래처 순매입',n(qty(x))+'개');c[1].metric('관련 상품 순판매',n(qty(y))+'개' if sc or not y.empty else '—');c[2].metric('판매/매입',pct(ratio(qty(y),qty(x))) if comparable else '—');c[3].metric('복수 조달처 상품',n(len(shared))+'종')
    st.caption('관련 상품 판매는 선택 기간에 매입한 품목의 정상 판매 이력입니다. 복수 조달처 상품은 다른 거래처 화면에서도 참고용으로 조회될 수 있으며, 전체 합산에는 중복 반영하지 않습니다.')
    if shared:st.info('복수 조달처 상품이 있어 전체 비율을 표시하지 않습니다. 단독 관측 품목만의 판매/매입: '+(pct(ratio(qty(y_single),qty(x_single))) if known else '—'))
    t1,t2=st.tabs(['월별 매입·판매','누적 매입·판매'])
    with t1:chart_qty(x,y)
    with t2:chart_qty(x,y,True)
    st.markdown('**상품별 판매성과 및 전산재고**')
    if not items.empty:
        if not known:items['판매/매입(%)']=np.nan
        if not sc:items.loc[~items['품목코드'].isin(set(y['연결품목코드']) if not y.empty else set()),'관련 순판매']=np.nan
        dates=sorted(stock['기준일'].unique(),reverse=True) if not stock.empty else []
        if dates:
            day=st.selectbox('재고 기준일',dates,format_func=lambda v:str(pd.Timestamp(v).date()),key='inv_stock_day');snap=stock.loc[stock['기준일'].eq(day)&stock['품목코드'].isin(codes)];items['순 전산재고']=items['품목코드'].map(snap.groupby('품목코드')['재고수량'].sum(min_count=1));snapshot_note(day)
        else:snap=pd.DataFrame()
        models=sorted(set(items['모델번호'].dropna())-{''});model=st.selectbox('모델번호',['전체']+models,key='inv_model');detail=items if model=='전체' else items.loc[items['모델번호'].eq(model)]
        show(detail,'supplier_item_quantity');labels=detail.set_index('품목코드')['품목명'].to_dict();sku=st.selectbox('상품 상세 선택',['전체']+detail['품목코드'].tolist(),key='inv_sku',format_func=lambda k:'전체' if k=='전체' else k+' · '+str(labels.get(k,'')))
        focus=set(detail['품목코드']) if sku=='전체' else {sku};xp=x.loc[x['연결품목코드'].isin(focus)];ys=y.loc[y['연결품목코드'].isin(focus)] if not y.empty else y
        if model!='전체' or sku!='전체':st.markdown('**선택 상품 월별 매입·판매**');chart_qty(xp,ys)
        l,r=st.columns(2)
        with l:
            st.markdown('**매장별 정상 판매수량**');by=group(ys,['창고명'],'수량');bar(by,'창고명','수량');show(by,'supplier_store_quantity')
        with r:
            st.markdown('**창고별 전산재고**');by=group(snap.loc[snap['품목코드'].isin(focus)],['창고명'],'재고수량') if not snap.empty else pd.DataFrame();bar(by,'창고명','재고수량');show(by,'supplier_stock_quantity')
        with st.expander('매입·판매 일자별 거래 상세'):
            show(xp[['거래일','연결품목코드','수량']].sort_values('거래일'),'supplier_receipt_days');show(ys[['거래일','연결품목코드','창고명','수량']].sort_values('거래일') if not ys.empty else ys,'supplier_sale_days')
    st.subheader('04. 매입 후 경과기간별 판매율 (조건부 FIFO)')
    st.caption('기초 스냅샷 당일 마감 가정, 전체 원본 창고를 단일 범위로 가정합니다. 기초재고부터 먼저 소진하며 내부 반출·자가사용·폐기는 판매에서 제외합니다. 음수·반품·수불 불일치 품목 및 같은 날 복수 거래처 조달 품목은 판단 유보합니다. 실제 로트 추적이 아닙니다.')
    st.caption('관측 종료일은 위 조회 종료일입니다. 30~180일 경과하지 않은 매입분은 해당 기간의 분모에서 제외합니다.')
    params=(revision,str(a),str(b),cat,sub)
    if st.button('매입 후 판매속도 계산',type='primary'):st.session_state['supplier_fifo_params']=params
    if st.session_state.get('supplier_fifo_params')==params:
        with st.spinner('FIFO 추정 및 재고수불 검증 중…'):lots,meta=calc_cached(revision,'supplier_fifo',(a,b,cat,sub),d)
        st.caption(' · '.join(f'{k}: {v}' for k,v in meta.items() if v is not None))
        if lots.empty:st.info('조건에 맞는 매입분이 없습니다. 위 사유를 확인하거나 재고 기준일 이후의 짧은 기간을 선택하세요.')
        else:
            z=lots.loc[lots['거래처'].eq(partner)&lots['품목코드'].isin(focus if not items.empty else codes)];observed=qty(x.loc[x['수량'].gt(0)]);valid=z['매입수량'].sum();st.caption(f'선택 범위 추정대상 매입 {n(valid)}개 / 거래처 양수 매입 {n(observed)}개 (상품 필터 적용 시 분자가 더 좁음). 미연결 거래와 범위 미확정 때문에 조건부 결과입니다.')
            if z.empty:st.info('선택한 거래처/상품에 추정 가능한 매입분이 없습니다.')
            else:
                curve=[]
                for t in DAYS:
                    eligible=z.loc[z[f'{t}일판매량'].notna()];den=eligible['매입수량'].sum();curve.append({'경과일':t,'추정 판매율':ratio(eligible[f'{t}일판매량'].sum(),den),'대상 매입수량':den})
                q=pd.DataFrame(curve);st.altair_chart(alt.Chart(q).mark_line(point=True,color=BLUE).encode(x=alt.X('경과일:O',title='매입 후 경과일'),y=alt.Y('추정 판매율:Q',scale=alt.Scale(domain=[0,100]),title='%'),tooltip=['경과일',alt.Tooltip('추정 판매율:Q',format='.1f'),'대상 매입수량']).properties(height=240),use_container_width=True);st.caption('경과일별 관측 가능 매입분이 달라 비율이 단조 증가하지 않을 수 있습니다.');show(q,'supplier_fifo_curve')
                h=cohort_table(z);hm=h.melt(id_vars='매입월',value_vars=[f'{t}일(%)' for t in DAYS],var_name='경과기간',value_name='판매율');st.markdown('**매입월별 추정 판매율**');st.altair_chart(alt.Chart(hm).mark_rect().encode(x=alt.X('경과기간:O',sort=[f'{t}일(%)' for t in DAYS],title=None),y=alt.Y('매입월:O',title=None),color=alt.Color('판매율:Q',scale=alt.Scale(scheme='blues',domain=[0,100]),title='%'),tooltip=['매입월','경과기간',alt.Tooltip('판매율:Q',format='.1f')]).properties(height=max(150,24*len(h))),use_container_width=True);show(h,'supplier_fifo_cohort');show(z,'supplier_fifo_lots')

elif menu in ['종합현황','거래처별 분석','상품별 분석','매장별 분석']:
    a,b=choose_period();pp=tx(p,a,b);ss=external(tx(s,a,b));fl,fr=st.columns(2);cat=fl.selectbox('대분류',['전체']+sorted(set(m.get('대분류',[]))-{'' ,'전체'}));subopts=sorted(set(subfilter(m,'대분류',cat).get('소분류',[]))-{'' ,'전체'});sub=fr.selectbox('소분류',['전체']+subopts)
    def cf(x):return subfilter(subfilter(x,'대분류',cat),'소분류',sub)
    pp,ss=cf(pp),cf(ss);st.caption('공급가액(VAT 제외) · 정상 매출은 내부 반출 제외 · 조달은 내부 입고 포함')
    gaps=[f'{label} {int(f["공급가액"].isna().sum()):,}행' for label,f in [('조달',pp),('정상 매출',ss)] if not f.empty and f['공급가액'].isna().any()]
    if gaps:st.caption('공급가액 미확정: '+', '.join(gaps)+' · 금액 지표는 확보 금액 기준 잠정치')
    for kind in ('매입현황','판매현황'):
        if not coverage(manifest,kind,a,b) or ('purchase' if kind=='매입현황' else 'sales') in d['blocked']:st.warning(f'{kind}: 선택 기간에 미등록/불완전 조회 구간이 있습니다. 표시 합계는 확보 자료만의 실적입니다.')
    if menu=='종합현황':
        prev_a=pd.Timestamp(a)-pd.DateOffset(years=1);prev_b=pd.Timestamp(b)-pd.DateOffset(years=1)
        ps=cf(external(tx(s,prev_a,prev_b)));prior=amount(ps);current=amount(ss)
        ok=coverage(manifest,'판매현황',a,b) and coverage(manifest,'판매현황',prev_a,prev_b) and 'sales' not in d['blocked'] 
        partial_amount=any(not f.empty and f['공급가액'].isna().any() for f in (ss,ps))
        delta=(f'{(current/prior-1)*100:+.1f}%'+(' (잠정)' if partial_amount else '')) if ok and pd.notna(prior) and prior>0 and pd.notna(current) else None
        c=st.columns(4);c[0].metric('외부 정상 매출',money(current),delta);c[1].metric('전체 조달액',money(amount(pp)));c[2].metric('외부 직접 매입',money(amount(external(pp))));c[3].metric('내부 조달',money(amount(internal(pp))))
        st.caption('전년 동기 증감률은 두 기간의 조회범위가 완전한 경우 표시. 공급가액 누락 시 관측금액 기준 잠정 비교')
        left,right=st.columns(2)
        with left:trend(ss,'판매현황',a,b,'월별 정상 매출')
        with right:trend(pp,'매입현황',a,b,'월별 전체 조달')
        if ok:
            q=monthly(ss,manifest,'판매현황',a,b);r=monthly(ps,manifest,'판매현황',prev_a,prev_b);q['구분']='선택기간';r['구분']='전년 동기';q['순서']=range(len(q));r['순서']=range(len(r));z=pd.concat([q,r]);z['억원']=z['금액']/1e8
            st.subheader('동일 기간 매출 비교'+(' · 잠정' if partial_amount else ''));st.altair_chart(alt.Chart(z).mark_bar().encode(x=alt.X('순서:O',title='기간 내 월 순서',axis=alt.Axis(labelExpr='datum.value + 1')),xOffset='구분:N',y='억원:Q',color=alt.Color('구분:N',scale=alt.Scale(domain=['전년 동기','선택기간'],range=[PALE,BLUE])),tooltip=['월','구분','억원']).properties(height=270),use_container_width=True)
        l,r=st.columns(2)
        with l:
            st.subheader('상품군별 매출');bar(group(ss,['대분류']),'대분류')
        with r:
            st.subheader('매장·창고별 매출 TOP 10');bar(group(ss,['창고명']),'창고명',top=10)
        st.subheader('데이터 상태');status=st.columns(3);status[0].metric('원본 파일',f'{len(sig):,}개');status[1].metric('상품마스터',f'{len(m):,}개');status[2].metric('검증 항목',f'{len(issues):,}건');st.caption('재고 및 공급처 귀속은 별도 메뉴에서 확인합니다. 부족상품·재배치·매입 적절성은 별도 메뉴에서 조건부로 검토할 수 있습니다.')
        with st.expander('재고 기준일별 합계 검증'):
            show(stock_check(d),'stock_check_overview')
    elif menu=='거래처별 분석':
        mode=st.radio('조달 경로',['전체','외부','내부'],horizontal=True);pool=pp if mode=='전체' else external(pp) if mode=='외부' else internal(pp)
        st.subheader('조달처별 매입금액');bar(group(pool,['거래처통합명']),'거래처통합명');show(group(pool,['거래유형','거래처통합명']),'partner_summary')
        names=sorted(set(pool.get('거래처통합명',[]))-{''})
        if not names:st.stop()
        partner=st.selectbox('상세 조달처',names);x=pool[pool['거래처통합명'].eq(partner)];single,multi=supplier_codes(p,partner);active=set(x.get('연결품목코드',[]))-{''};single&=active;multi&=active
        y=codefilter(ss,single);z=codefilter(ss,multi);q,day=stock_at(single);snapshot_note(day)
        c=st.columns(4);c[0].metric('선택 조달액',money(amount(x)));c[1].metric('단일 관측 조달처 상품 매출',money(amount(y)));c[2].metric('해당 상품 전산재고',n(amount(q,'재고수량'))+'개');c[3].metric('복수 조달처 공용 품목',f'{len(multi):,}개')
        st.info('단일 조달처는 확보된 전체 매입 이력에서만 판단합니다. 이월재고의 원 공급처와 실제 판매 로트는 미확정입니다. 공용품목 매출은 별도 표시하며 거래처 실적에 합산하지 않습니다.')
        l,r=st.columns(2)
        with l:trend(x,'매입현황',a,b,'월별 조달액')
        with r:trend(y,'판매현황',a,b,'단일 관측 조달처 상품 매출')
        if not q.empty:st.subheader('창고별 전산재고');bar(group(q,['창고명'],'재고수량'),'창고명','재고수량')
        st.subheader('공용 상품 · 귀속 미확정');st.caption('동일 상품이 다른 조달처에도 나타나므로 거래처별 합산 금지');show(group(z,['연결품목코드']),'shared_sales')
        st.subheader('조달 상품 상세');
        detail=x.loc[x['연결품목코드'].ne('')].groupby(['모델번호','연결품목코드'],as_index=False).agg(조달수량=('수량','sum'),조달금액=('공급가액','sum'));detail['조달구분']=detail['연결품목코드'].map(lambda k:'단일 관측 조달처' if k in single else '복수/미확정');
        if not y.empty:detail=detail.merge(y.groupby('연결품목코드',as_index=False).agg(관련판매수량=('수량','sum'),관련매출=('공급가액','sum')),on='연결품목코드',how='left',validate='one_to_one')
        if not q.empty:detail=detail.merge(q.groupby('품목코드',as_index=False)['재고수량'].sum().rename(columns={'품목코드':'연결품목코드','재고수량':'관련전산재고'}),on='연결품목코드',how='left',validate='one_to_one')
        show(detail.sort_values('조달금액',ascending=False),'supplier_products');st.subheader('참고 원가');show(purchase_prices(x),'supplier_prices')
    elif menu=='상품별 분석':
        mm=cf(m);term=st.text_input('품목명 / 모델번호 / 바코드 / 품목코드 검색')
        if term:
            mask=pd.Series(False,index=mm.index)
            for c in ['품목명','모델번호','바코드','품목코드']:mask|=mm[c].astype(str).str.contains(term,case=False,regex=False,na=False)
            mm=mm[mask]
        if mm.empty:st.info('검색 결과 없음');st.stop()
        opts=sorted(set(mm['모델번호'])-{''});model=st.selectbox('모델 선택',['전체 검색 결과']+opts);mm=mm if model=='전체 검색 결과' else mm[mm['모델번호'].eq(model)]
        codes=set(mm['품목코드']);x=codefilter(pp,codes);y=codefilter(ss,codes);q,day=stock_at(codes);snapshot_note(day)
        c=st.columns(4);c[0].metric('조달수량',n(amount(x,'수량')));c[1].metric('정상 판매수량',n(amount(y,'수량')));c[2].metric('정상 매출',money(amount(y)));c[3].metric('전산재고',n(amount(q,'재고수량')))
        st.caption('고유 품목코드 연결 행 기준 · 미확정 판매 제외')
        if not y.empty and model!='전체 검색 결과':
            h=group(y,['COLOR','SIZE'],'수량').head(250);st.subheader('색상 × 사이즈 판매량 (최대 250개 조합)');st.altair_chart(alt.Chart(h).mark_rect().encode(x='SIZE:N',y='COLOR:N',color=alt.Color('수량:Q',scale=alt.Scale(scheme='blues')),tooltip=['COLOR','SIZE','수량']).properties(height=min(500,max(180,h['COLOR'].nunique()*25))),use_container_width=True)
        l,r=st.columns(2)
        with l:st.subheader('판매수량 상위 매장');bar(group(y,['창고명'],'수량'),'창고명','수량')
        with r:st.subheader('창고별 재고');bar(group(q,['창고명'],'재고수량'),'창고명','재고수량')
        st.subheader('월별 판매');trend(y,'판매현황',a,b,'정상 매출');st.subheader('상세 품목');show(mm,'product_master');show(purchase_prices(x),'product_prices')
    else:
        st.subheader('매장별 정상 매출');bar(group(ss,['창고명']),'창고명');show(group(ss,['창고명']),'store_sales')
        v=d['visitors'];st.subheader('입장객 대비 매출')
        if not v.empty and not ss.empty:
            facility=st.selectbox('입장객 시설',sorted(v['시설명'].unique()));wh=st.multiselect('동일 시설의 판매 창고를 직접 선택',sorted(s['창고명'].unique()),default=[w for w in config.get('visitor_mapping',{}).get(facility,[]) if w in set(s['창고명'])] if isinstance(config.get('visitor_mapping',{}).get(facility,[]),list) else [])
            if wh:
                vv=v[v['시설명'].eq(facility)].copy();du=vv.duplicated('월',False);vv=vv[~du];vv=vv[vv['월'].between(pd.Timestamp(a).to_period('M').start_time,pd.Timestamp(b).to_period('M').start_time)];vv['월']=vv['월'].dt.strftime('%Y-%m');z=monthly(ss[ss['창고명'].isin(wh)],manifest,'판매현황',a,b,blocked='sales' in d['blocked']);z=z.merge(vv[['월','입장객수']],on='월',how='left');full=z['월'].map(lambda t:pd.Period(t).start_time>=pd.Timestamp(a) and pd.Period(t).end_time.normalize()<=pd.Timestamp(b));z['1인당 매출']=z['금액'].div(z['입장객수'].where(z['입장객수'].gt(0)&full));st.caption('월 전체 조회·양수 입장객·매장 직접 매핑 기준. 중복 월 및 부분 월의 1인당 매출은 미산출.');show(z,'visitor_sales')
            else:st.info('입장객과 창고 명칭의 실제 대응을 확인한 후 선택해 주세요. 임의 매핑하지 않습니다.')
        else:st.info('입장객 또는 판매자료가 없습니다.')
elif menu=='재고 건전성':
    if stock.empty:st.info('재고 자료 없음');st.stop()
    day=st.selectbox('재고 기준일',sorted(stock['기준일'].unique(),reverse=True),format_func=lambda v:str(pd.Timestamp(v).date()))
    snapshot_note(day);window=st.selectbox('장기 미판매 검토 기준 (일)',[30,60,90,180,365],index=3)
    with st.spinner('창고별 판매 이력과 재고 대조 중…'):h=calc_cached(revision,'health',(day,window),d)
    if h.empty:st.info('양수 재고가 없습니다.');st.stop()
    l,r=st.columns(2);wh=l.multiselect('창고 (미선택 전체)',sorted(h['창고명'].unique()));cats=r.multiselect('대분류 (미선택 전체)',sorted(h['대분류'].dropna().unique()) if '대분류' in h else [])
    if wh:h=h[h['창고명'].isin(wh)]
    if cats:h=h[h['대분류'].isin(cats)]
    term=st.text_input('품목코드 / 모델 / 품목명 검색');
    if term:
        mask=pd.Series(False,index=h.index)
        for col in ['품목코드','품목명','모델번호']:
            if col in h:mask|=h[col].astype(str).str.contains(term,case=False,regex=False,na=False)
        h=h[mask]
    stale=h[h['관리구분'].eq('장기 미판매 검토')];unknown=h[h['관리구분'].eq('판단 유보')]
    c=st.columns(4);c[0].metric('양수 보유재고',n(amount(h,'재고수량'))+'개');c[1].metric('장기 미판매 검토',n(amount(stale,'재고수량'))+'개');c[2].metric('장기 미판매 참고원가',money(amount(stale,'참고재고원가')));c[3].metric('판단 유보 재고',n(amount(unknown,'재고수량'))+'개')
    st.info('최종 정상 판매일 기준 미판매 기간입니다. 개별 재고의 실제 보유기간이 아닙니다. 연속 조회 내 판매가 없으면 확인 가능한 최소 기간만 표시합니다. 계절 휴장·미연결 판매 영향이 있으므로 악성재고 확정 금지.')
    st.caption('참고원가: 기준일 이전 양수 조달 중 단가 비교상 특이사항 없는 거래의 가중평균. 기초재고 원가 미반영, 원가 미확인 재고는 금액 집계 제외. 양수 재고만 표시, 음수는 데이터 품질에서 확인.')
    if not h.empty:st.caption(f"원가 산정 가능 재고 비중: {h.loc[h['참고조달단가'].notna(),'재고수량'].sum()/max(1,h['재고수량'].sum()):.1%}")
    l,r=st.columns(2)
    with l:st.subheader('창고별 양수재고');bar(group(h,['창고명'],'재고수량'),'창고명','재고수량')
    with r:st.subheader('장기 미판매 재고 집중 창고');bar(group(stale,['창고명'],'재고수량'),'창고명','재고수량')
    mode=st.radio('상세 조회',['장기 미판매 검토','전체 양수재고','판단 유보'],horizontal=True);z=stale if mode=='장기 미판매 검토' else unknown if mode=='판단 유보' else h
    show(z.sort_values(['참고재고원가','재고수량'],ascending=False),'inventory_health')
elif menu=='매입 후 판매율':
    days=sorted(d['stock_totals']['기준일'].unique()) if not d['stock_totals'].empty else []
    if len(days)<2:st.info('재고 스냅샷 두 시점 이상 필요');st.stop()
    c=st.columns(2);b=c[0].selectbox('기말 재고 기준일',days[1:][::-1],format_func=lambda v:str(pd.Timestamp(v).date()));starts=[x for x in days if x<b];a=c[1].selectbox('기초 재고 기준일',starts[::-1],format_func=lambda v:str(pd.Timestamp(v).date()))
    st.caption('기초 기준일 당일 제외 · 기말 당일 포함 · 모든 원본 창고를 동일 범위라고 가정 · 내부 조달 포함, 정상 판매와 내부 반출 구분')
    with st.spinner('기초·기말과 거래내역 대조 중…'):z,complete,unresolved=calc_cached(revision,'sellthrough',(a,b),d)
    if z.empty:st.info('분석 대상 없음');st.stop()
    st.warning('조건부 범위이며 실제 매입 로트의 판매율이 아닙니다. 부서 범위와 이관 중복 미확정, 미연결 거래 영향 가능. 신규 발주 확정에 사용하지 마세요.')
    if not complete:st.error('조회기간이 불완전하여 추정 판매율 계산을 중단했습니다. 관측된 수량만 표시합니다.')
    st.caption(f'선택 기간 전체 미연결 거래 {unresolved:,}행 · 품목별 수불차이 및 음수·반품·누락 검토 후 추정 가능 품목만 표시')
    partner=st.selectbox('관측 단일 조달처',['전체']+sorted(z.loc[z['조달처수'].eq(1),'관측조달처'].unique()));cat=st.selectbox('대분류',['전체']+sorted(z['대분류'].dropna().unique()) if '대분류' in z else ['전체']);z=subfilter(z,'대분류',cat)
    if partner=='전체':
        st.subheader('조달처별 조건부 판매율 비교')
        g=z[z['조달'].gt(0)&z['조달처수'].eq(1)].copy()
        if not g.empty:
            g['평가조달량']=g['조달'].where(g['평가상태'].eq('조건부 추정 가능'),0)
            g['평가품목']=g['평가상태'].eq('조건부 추정 가능').astype(int)
            summary=g.groupby('관측조달처',as_index=False).agg(전체조달량=('조달','sum'),평가조달량=('평가조달량','sum'),평가품목=('평가품목','sum'),최소판매량=('추정최소판매량','sum'),최대판매량=('추정최대판매량','sum'))
            den=summary['평가조달량'].where(summary['평가조달량'].gt(0));summary['최소판매율(%)']=100*summary['최소판매량']/den;summary['최대판매율(%)']=100*summary['최대판매량']/den;summary['평가대상비중(%)']=100*summary['평가조달량']/summary['전체조달량'];summary.loc[den.isna(),['최소판매량','최대판매량']]=np.nan
            show(summary.sort_values('전체조달량',ascending=False),'supplier_sellthrough')
            st.caption('복수 공급처·미확정 제외. 평가 대상 조달량 비중이 낮으면 거래처 전체 성과로 해석하지 마세요.')
    if partner!='전체':z=z[z['조달처수'].eq(1)&z['관측조달처'].eq(partner)]
    z=z[z['조달'].gt(0)];ok=z[z['평가상태'].eq('조건부 추정 가능')]
    den=ok['조달'].sum();total=z['조달'].sum();c=st.columns(4);c[0].metric('관측 순조달량',n(total)+'개');c[1].metric('추정 대상 조달량',n(den)+'개');c[2].metric('추정 판매율 범위',f"{ok['추정최소판매량'].sum()/den:.1%} ~ {ok['추정최대판매량'].sum()/den:.1%}" if den>0 else '—');c[3].metric('평가 대상 조달량 비중',f'{den/total:.1%}' if total>0 else '—')
    st.caption('최소 판매량=max(0, 정상판매−기초), 최대 판매량=min(정상판매, 당기조달). 추가 미기록 입고·로트 추적 없이 계산하는 조건부 범위. 공급처별 선택은 전체 확보 기간 단일 관측 조달처 상품만 포함하며 해당 공급처 실제 판매 귀속은 아님.')
    if not z.empty:st.subheader('평가 제외 사유 및 대상 규모');bar(group(z,['평가상태'],'조달'),'평가상태','조달')
    if not ok.empty:
        st.subheader('추정 판매율 범위 · 조달량 상위 20개');plot=ok.nlargest(20,'조달');st.altair_chart(alt.Chart(plot).mark_rule(strokeWidth=5,color=BLUE).encode(y=alt.Y('품목코드:N',sort=alt.SortField(field='조달',order='descending'),title=None),x=alt.X('추정최소판매율(%):Q',scale=alt.Scale(domain=[0,100]),title='추정 정상 판매율 (%)'),x2='추정최대판매율(%):Q',tooltip=['품목코드','조달','정상판매','추정최소판매율(%)','추정최대판매율(%)']).properties(height=420),use_container_width=True)
    mode=st.radio('상세 조회',['전체 조달품목','조건부 추정 가능','판단 유보'],horizontal=True);detail=z if mode=='전체 조달품목' else ok if mode=='조건부 추정 가능' else z[z['평가상태'].ne('조건부 추정 가능')];show(detail.sort_values('조달',ascending=False),'sellthrough')
elif menu=='창고이동 분석':
    a,b=choose_period();t=tx(d['transfer'],a,b);st.caption('창고이동은 매입·외부 매출이 아닙니다. 전표상 이동량 기준 · 음수 이동 포함 · 취소 및 중복 확인 필요')
    if t.empty:st.info('이동 자료 없음');st.stop()
    if not coverage(manifest,'창고이동',a,b) or 'transfer' in d['blocked']:st.warning('이동 조회기간 불완전: 관측 자료만 표시')
    l,r=st.columns(2);fr=l.multiselect('출고 창고',sorted(t['출고창고명'].unique()));to=r.multiselect('입고 창고',sorted(t['입고창고명'].unique()))
    if fr:t=t[t['출고창고명'].isin(fr)]
    if to:t=t[t['입고창고명'].isin(to)]
    cat=st.selectbox('대분류',['전체']+sorted(set(t['대분류'])-{'','전체'}));t=subfilter(t,'대분류',cat)
    c=st.columns(3);c[0].metric('순 이동수량',n(amount(t,'수량')));c[1].metric('이동 기록',f'{len(t):,}행');c[2].metric('연결 품목',f"{t.loc[t['연결품목코드'].ne(''),'연결품목코드'].nunique():,}개")
    l,r=st.columns(2)
    with l:st.subheader('출고 창고');bar(group(t,['출고창고명'],'수량'),'출고창고명','수량')
    with r:st.subheader('입고 창고');bar(group(t,['입고창고명'],'수량'),'입고창고명','수량')
    st.subheader('창고 간 이동 경로');show(group(t,['출고창고명','입고창고명'],'수량'),'transfer_routes');st.subheader('품목별 이동내역');show(group(t,['연결품목코드','출고창고명','입고창고명'],'수량'),'transfer_products')
elif menu in ['부족상품·긴급발주','재고 재배치']:
    if stock.empty:st.info('재고 자료 없음');st.stop()
    dates=sorted(stock['기준일'].unique(),reverse=True)
    day=st.selectbox('분석 재고 기준일',dates,format_func=lambda x:str(pd.Timestamp(x).date()))
    whs=sorted(set(stock.loc[stock['기준일'].eq(day),'창고명'])-{''})
    age=(pd.Timestamp.now(tz='Asia/Seoul').tz_localize(None).normalize()-pd.Timestamp(day)).days
    st.warning(f'기준일 {pd.Timestamp(day).date()} · 현재로부터 {age}일 경과. 과거 스냅샷 기반 시뮬레이션이며 실시간 발주 지시가 아닙니다. 미입고 발주잔량·확정 납기·예약재고 미확보.')
    if not config.get('warehouse_scope_confirmed') or not config.get('snapshot_timing_confirmed'):
        st.warning('테마팀 창고 범위/재고 기준시점 미확정. 모든 결과는 검토 후보이며 발주 확정 금지.')
    st.caption('선택한 창고 안에서만 재배치·조달을 계산합니다. 신규 상품 및 운영 종료 매장, 실제 이동 소요일은 담당자가 별도 확인해야 합니다.')
    defaults=[x for x in whs if x not in config.get('excluded_warehouses',[]) and namekey(x) not in {namekey('영우 총판'),namekey('영우_총판'),namekey('영우 온라인'),namekey('영우_온라인')}]
    wh=st.multiselect('검토할 창고 범위 (실제 테마팀 창고인지 확인)',whs,default=defaults)
    if not wh:st.info('검토 창고를 선택하세요.');st.stop()
    with st.form('plan_params'):
        c=st.columns(4);lead=c[0].number_input('납기 가정(일)',min_value=1,max_value=180,value=7);safety=c[1].number_input('안전재고(일)',min_value=0,max_value=90,value=7);review=c[2].number_input('발주 주기(일)',min_value=1,max_value=90,value=14);window=c[3].selectbox('최근 판매 조회일수',[14,30,60,90],index=1)
        method=st.radio('수요 기준',['전년 동일 예정기간','최근 판매속도'],horizontal=True)
        st.caption('전년 동일 예정기간: 기준일 다음날부터 납기+안전+발주주기에 해당하는 기간을 1년 전으로 이동하여 비교. 최근 판매속도는 계절 변화에 취약합니다.')
        submitted=st.form_submit_button('검토 목록 계산',type='primary')
    params=(revision,str(day),tuple(wh),int(lead),int(safety),int(review),int(window),method)
    if submitted:
        with st.spinner('품목별 수요·재고 및 중복 없는 재배치 계산 중…'):
            st.session_state['planning_result']=(params,planning(d,day,wh,lead,safety,review,window,method))
    result=st.session_state.get('planning_result')
    if result is None or result[0]!=params:st.info('범위와 조건을 확인하고 검토 목록 계산을 눌러주세요.');st.stop()
    z,local,moves,info=result[1]
    st.caption(f"수요 조회기간 {info['start'].date()} ~ {info['end'].date()} · 정상 외부 순판매만 사용 · 미연결 {info['unresolved']:,}행 / 수량누락 {info['missing_qty']:,}행")
    if not info['complete']:st.error('판매 조회기간 불완전: 부족량과 재배치량을 산출하지 않습니다.')
    if z.empty:st.info('검토 대상 없음');st.stop()
    st.info('재발주 기준 = 일평균 수요 × (납기+안전일수), 목표재고 = 일평균 수요 × (납기+안전+발주주기). 재배치는 즉시 도착하고 이동비용이 없다고 가정. 미연결 판매·품절로 제한된 판매·폐점 및 내부 반출 수요 등은 충분히 반영되지 않습니다. 판매 관측이 없다는 이유로 실제 수요가 없다고 확정하지 않습니다.')
    if menu=='부족상품·긴급발주':
        c=st.columns(4);c[0].metric('긴급 조달 검토 품목',n(z['우선순위'].eq('긴급 조달 검토').sum()));c[1].metric('조달 검토 품목',n(z['우선순위'].eq('조달 검토').sum()));c[2].metric('재배치 후 목표재고 부족량',n(z['조달검토량'].sum(min_count=1)));c[3].metric('판단 유보 품목',n((~z['평가가능']).sum()))
        st.subheader('품목별 조달 검토 리스트')
        l,r=st.columns(2);status=l.multiselect('우선순위',['긴급 조달 검토','조달 검토','재배치 우선','목표재고 미달','판단 유보','유지/수요 미관측'],default=['긴급 조달 검토','조달 검토','목표재고 미달']);cat=r.selectbox('대분류',['전체']+sorted(z['대분류'].dropna().unique()) if '대분류' in z else ['전체'])
        z=subfilter(z,'대분류',cat)
        if status:z=z[z['우선순위'].isin(status)]
        term=st.text_input('품목코드 / 모델 / 상품명 / 관측 조달처 검색')
        if term:
            mask=pd.Series(False,index=z.index)
            for col in ['품목코드','모델번호','품목명','관측조달처']:
                if col in z:mask|=z[col].astype(str).str.contains(term,case=False,regex=False,na=False)
            z=z[mask]
        rank={'긴급 조달 검토':0,'조달 검토':1,'목표재고 미달':2,'재배치 우선':3,'판단 유보':4,'유지/수요 미관측':5}
        z=z.assign(_rank=z['우선순위'].map(rank)).sort_values(['_rank','조달검토량'],ascending=[True,False]).drop(columns='_rank')
        show(z,'planning_purchase')
        st.subheader('창고별 상세 부족량 및 커버일');show(local[local['품목코드'].isin(z['품목코드'])].sort_values('재배치후부족량',ascending=False),'planning_warehouse')
    else:
        c=st.columns(3);c[0].metric('재배치 검토 품목',n(moves['품목코드'].nunique()) if not moves.empty else '0');c[1].metric('검토 이동량',n(moves['이동검토량'].sum()) if info['complete'] else '—');c[2].metric('이동 경로',n(len(moves)))
        if moves.empty:st.info('조건에 맞는 재배치 후보 없음.');st.stop()
        l,r=st.columns(2);fr=l.multiselect('보내는 창고',sorted(moves['출고창고'].unique()));to=r.multiselect('받는 창고',sorted(moves['입고창고'].unique()));cat=st.selectbox('대분류',['전체']+sorted(moves['대분류'].dropna().unique()) if '대분류' in moves else ['전체']);moves=subfilter(moves,'대분류',cat)
        if fr:moves=moves[moves['출고창고'].isin(fr)]
        if to:moves=moves[moves['입고창고'].isin(to)]
        st.subheader('창고별 이동 후보');bar(group(moves,['출고창고'],'이동검토량'),'출고창고','이동검토량');show(group(moves,['출고창고','입고창고'],'이동검토량'),'plan_routes');show(moves.sort_values('이동검토량',ascending=False),'plan_moves')
        st.caption('보내는 창고의 목표재고를 남기는 조건으로 배정. 필터는 이미 계산된 전체 배정 결과의 일부를 표시합니다.')
elif menu=='매입 적절성 검토':
    days=sorted(d['stock_totals']['기준일'].unique()) if not d['stock_totals'].empty else []
    if len(days)<2:st.info('기초·기말 재고 스냅샷 필요');st.stop()
    c=st.columns(2);b=c[0].selectbox('기말 기준일',days[1:][::-1],format_func=lambda v:str(pd.Timestamp(v).date()));a=c[1].selectbox('기초 기준일',[v for v in days if v<b],format_func=lambda v:str(pd.Timestamp(v).date()))
    l,r=st.columns(2);low=l.slider('과다 검토: 추정 최대 판매율 이하 (%)',0,70,40);high=r.slider('높은 판매율: 추정 최소 판매율 이상 (%)',71,100,90)
    st.warning('실제 발주일·발주잔량·품절일이 없어 과다/과소 의심을 선별하는 화면입니다. 연간 적절성은 연초·연말 스냅샷 필요. 현재는 선택한 스냅샷 사이의 전산 조달 실적만 평가합니다. 모든 원본 창고 동일 범위 가정.')
    with st.spinner('기초·기말 및 거래 수불 대조 중…'):z,complete,unresolved=calc_cached(revision,'review',(a,b,low,high),d)
    if z.empty:st.info('평가 대상 없음');st.stop()
    if not complete:st.error('거래 조회기간 불완전: 평가 유보')
    st.caption(f'미연결 거래 {unresolved:,}행 · 정상 판매율은 내부 반출 제외 · 실제 공급처별 판매 로트 미확정')
    c=st.columns(4);c[0].metric('당기 순조달 품목',n(len(z)));c[1].metric('과다 검토',n(z['평가'].eq('과다 조달 검토').sum()));c[2].metric('과소 의심',n(z['평가'].eq('과소 조달 의심').sum()));c[3].metric('판단 유보',n(z['평가'].eq('판단 유보').sum()))
    counts=z['평가'].value_counts().rename_axis('평가').reset_index(name='품목수');bar(counts,'평가','품목수')
    l,r=st.columns(2);status=l.multiselect('평가 유형',sorted(z['평가'].unique()));cat=r.selectbox('대분류',['전체']+sorted(z['대분류'].dropna().unique()) if '대분류' in z else ['전체']);z=subfilter(z,'대분류',cat)
    if status:z=z[z['평가'].isin(status)]
    st.caption('과다: 조건부 최대 판매율이 기준 이하이며 잔량 존재. 과소: 기말 0 및 정상 판매 존재(품절 확정 아님). 그 외에는 적정 발주로 확정하지 않습니다.')
    show(z.sort_values('조달',ascending=False),'purchase_review')
elif menu=='AI 매출예측·사업계획':
    from models.forecast import daily_sales,full_months,business_plan,scenario,allocate,visitor_plan,MODELS
    st.caption('정상 외부 매출 · 공급가액(VAT 제외) · 일별 LSTM + 계절성 비교 · 실제 사업계획 확정값 아님')
    if s.empty or 'sales' in d['blocked']:st.error('판매자료 미등록 또는 중복기간 오류: 예측을 실행할 수 없습니다.');st.stop()
    allow=st.checkbox('금액 누락 행을 제외한 확보 실적으로 잠정 예측',value=True,help='해제하면 공급가액 누락 행이 있는 날짜를 학습 및 완전 월에서 제외합니다. 누락 금액은 0으로 대체하지 않습니다.')
    series=daily_sales(s,manifest,False,allow);hm=full_months(series);known=hm.dropna()
    if known.empty:st.warning('조건을 만족하는 완전 월이 없습니다. 데이터 품질을 확인하거나 잠정 예측을 선택하세요.');st.stop()
    cols=st.columns(2);cut=cols[0].selectbox('학습 기준일 (완료 월말)',list(reversed([m.end_time.normalize() for m in known.index])),format_func=lambda q:str(q.date()))
    years=[cut.year+1,cut.year];year=cols[1].selectbox('계획 연도',years)
    miss=external(s);miss=miss[miss['거래일'].le(cut)];missn=int(miss['공급가액'].isna().sum())
    if missn:st.warning(f'학습 기준일까지 정상 판매 공급가액 미확정 {missn:,}행. '+('확보 금액만 합산한 잠정 실적으로 학습합니다.' if allow else '해당 날짜는 학습 및 완전 월에서 제외합니다.'))
    params=(revision,bool(allow),year,str(cut))
    if st.button('예측 모델 계산 / 갱신',type='primary'):
        st.session_state['forecast_params']=params
    if st.session_state.get('forecast_params')!=params:
        st.info('학습 기준과 계획연도를 확인한 뒤 예측 모델 계산을 눌러주세요.');st.stop()
    with st.spinner('일별 LSTM 학습 및 시간순 검증 중…'):plan,bt,scores,meta,hist=forecast_cached(series,year,cut)
    if plan.empty:st.warning('예측 가능 자료가 없습니다.');st.stop()
    st.subheader('01. 예측 모형 검증')
    c=st.columns(3);c[0].metric('자동 선정 모형',meta['선택모형']);c[1].metric('LSTM 학습 표본',n(meta['LSTM 학습표본']));c[2].metric('학습 기준일',meta['학습기준일'])
    st.caption('일별 전년 동기 14일 매출 시퀀스와 달력 변수를 사용하는 소형 NumPy LSTM. 최근 최대 6개월의 순차적 1개월 앞 예측 WAPE를 비교합니다. 연간 예측 정확도를 보장하지 않으며 성수기 관측은 약 2회입니다.')
    if not scores.empty:
        st.altair_chart(alt.Chart(scores).mark_bar(color=BLUE).encode(y=alt.Y('모형:N',sort='x',title=None),x=alt.X('WAPE(%):Q',title='WAPE (%) · 낮을수록 우수'),tooltip=['모형','검증월',alt.Tooltip('WAPE(%):Q',format='.2f'),alt.Tooltip('편향(%):Q',format='.2f')]).properties(height=150),use_container_width=True);show(scores,'forecast_scores')
    else:st.info('전년 동월 비교 가능한 검증기간이 부족합니다.')
    with st.expander('검증 월별 실제 및 예측 상세'):
        show(bt,'forecast_backtest')
    choice=st.selectbox('사업계획 기준 모형',['자동 선정']+MODELS)
    if choice!='자동 선정':
        plan=plan.copy();future=plan['실적'].isna() & plan[choice].notna();plan.loc[future,'기준전망']=plan.loc[future,choice];plan.loc[future,'적용모형']=choice;other=plan['실적'].isna() & plan[choice].isna() & plan['기준전망'].notna();plan.loc[other,'적용모형']=plan.loc[other,'적용모형']+' (선택모형 미산출 대체)'
    st.subheader('02. 경제환경 및 입장객 시나리오')
    st.caption('기준 모형 대비 추가 변화율입니다. 과거에 이미 반영된 성장과 중복 적용하지 않도록 기본값은 0. GDP·물가의 미래 전망은 직접 입력하며 외부 데이터 자동 수집이나 인과계수 학습은 하지 않습니다.')
    a,b,c=st.columns(3);visitor=a.number_input('입장객 추가 변화율 (%)',-80.,100.,0.,step=1.);spend=b.number_input('1인당 매출 추가 변화율 (%)',-80.,100.,0.,step=1.);spread=c.number_input('낙관·보수 전망 폭 (%)',0.,80.,5.,step=1.)
    with st.expander('경제 변수 민감도 (선택 가정)'):
        a,b,c,e=st.columns(4);gdp=a.number_input('GDP 기준 대비 변화 (%p)',-20.,20.,0.,step=.1);gb=b.number_input('GDP 민감도',-5.,5.,0.,step=.1);cpi=c.number_input('물가 기준 대비 변화 (%p)',-20.,20.,0.,step=.1);cb=e.number_input('물가 민감도',-5.,5.,0.,step=.1)
        st.caption('1인당 매출 추가 변화 = 직접 입력 변화율 + GDP 변화×민감도 + 물가 변화×민감도. 민감도는 사용자 가정이며 학습 결과가 아닙니다.')
    q=scenario(plan,visitor,spend,gdp,cpi,gb,cb,spread)
    def annual(col):return q[col].sum(min_count=12)
    c=st.columns(4);c[0].metric('보수적 연간 전망',money(annual('보수적')));c[1].metric('기준 연간 전망',money(annual('기준')));c[2].metric('낙관적 연간 전망',money(annual('낙관적')));c[3].metric('실적 확정 월',f"{q['실적'].notna().sum()}/12")
    if q['기준'].isna().any():st.warning('예측 불가 월이 존재하여 연간 합계는 표시하지 않습니다. 누락 월을 0으로 보지 않습니다.')
    st.caption('시나리오 범위는 사용자가 정한 변화 폭이며 통계적 신뢰구간이 아닙니다. 확인된 과거 실적은 시나리오로 변경하지 않습니다.')
    st.subheader('03. 월별 매출계획 및 Rolling Forecast')
    z=q.melt(id_vars='월',value_vars=['실적','기준','보수적','낙관적'],var_name='구분',value_name='금액');z['억원']=z['금액']/1e8
    st.altair_chart(alt.Chart(z).mark_line(point=True).encode(x=alt.X('월:O',title=None,axis=alt.Axis(labelAngle=-40)),y=alt.Y('억원:Q',title='억원'),color=alt.Color('구분:N',scale=alt.Scale(domain=['실적','기준','보수적','낙관적'],range=[NAVY,BLUE,'#A9B8CA','#62A8A7'])),tooltip=['월','구분',alt.Tooltip('억원:Q',format='.2f')]).properties(height=280),use_container_width=True)
    target=st.number_input('최초 연간 사업계획 목표 (억원, 0=미설정)',min_value=0.,value=0.,step=1.)
    if target>0 and pd.notna(annual('기준')):st.metric('예상 연간 목표 달성률',f"{annual('기준')/1e8/target*100:.1f}%")
    show(q,'annual_sales_forecast');st.caption('기준일/계획연도를 변경하면 완료 월 실적 + 이후 전망으로 재계산합니다. 2년 전 동월 사용 여부는 참조월로 표시합니다. 최초 목표와 전망은 파일로 저장해 보존하세요. 서버 영구 저장은 하지 않습니다.')
    st.subheader('04. 매장별·상품군별 계획 배분')
    field=st.radio('배분 기준',['창고명','대분류'],horizontal=True);split=allocate(q,s,field)
    if not split.empty:
        vals=split.groupby(field,as_index=False).agg(공급가액=('매출',lambda x:x.sum(min_count=1)),예상수량=('판매수량',lambda x:x.sum(min_count=1))).sort_values('공급가액',ascending=False);bar(vals,field);show(vals,'forecast_allocation_summary');show(split,'forecast_allocation_detail')
        st.caption('각 월의 참조월 양수 순매출 구성비로 회사 전망을 배분합니다. 매장별 독립 LSTM이 아니며 신규·폐점 매장 및 품절 효과는 별도 검토가 필요합니다. 예상 수량은 참조월 금액·수량 확인 행의 평균단가를 활용한 참고치입니다.')
        if field=='대분류':
            st.markdown('**상품군 조달계획 시뮬레이션**');cat=st.selectbox('상품군',sorted(split[field].unique()));future=split[(split[field].eq(cat)) & split['구분'].eq('배분 전망')];expected=future['판매수량'].sum(min_count=1)
            missing_months=set(q.loc[q['실적'].isna(),'월'])-set(future['월']);st.caption('미래 판매수량 배분을 사용합니다. 최신 재고가 계획 시작일과 일치하지 않아 실제 이월재고를 자동 차감하지 않습니다.')
            a,b,c=st.columns(3);opening=a.number_input('계획 시작 가용재고 (가정)',min_value=0,step=100);ending=b.number_input('목표 기말재고 (가정)',min_value=0,step=100);unit=c.number_input('예상 조달단가 (원, 가정)',min_value=0,step=100)
            if pd.notna(expected) and not missing_months and future['판매수량'].notna().all():
                need=max(0,int(np.ceil(expected+ending-opening)));a,b,c=st.columns(3);a.metric('예상 미래 판매수량',n(expected));b.metric('신규 조달 검토량',n(need));c.metric('조달예산 참고값',money(need*unit) if unit>0 else '미설정')
            else:st.info('해당 상품군의 일부 미래 월 수량 근거가 없어 연간 조달량을 산출하지 않습니다.')
    else:st.info('배분 가능한 전망 자료가 없습니다.')
    st.subheader('05. 입장객 기반 매장 매출예측')
    v=d['visitors'];st.caption('시설명과 실제 판매 창고를 직접 확인한 뒤 선택합니다. 별도 매장 예측 결과이며 위 전사 전망에 더하지 않습니다.')
    if not v.empty:
        facility=st.selectbox('입장객 시설',sorted(v['시설명'].unique()));wh=st.multiselect('동일 시설의 판매 창고',sorted(set(s['창고명'])-{''}),default=[w for w in config.get('visitor_mapping',{}).get(facility,[]) if w in set(s['창고명'])] if isinstance(config.get('visitor_mapping',{}).get(facility,[]),list) else [])
        vv=v[v['시설명'].eq(facility)].copy();vv=vv[~vv.duplicated('월',False)];vv=vv[vv['월'].dt.to_period('M').dt.end_time.dt.normalize().le(cut)];vs=vv.set_index(vv['월'].dt.to_period('M'))['입장객수'];pairs=[(val,vs.get(m-12,np.nan)) for m,val in vs.items() if pd.notna(val) and val>0 and pd.notna(vs.get(m-12,np.nan)) and vs[m-12]>0 and m.year==cut.year];growth=(sum(a for a,b in pairs)/sum(b for a,b in pairs)-1)*100 if pairs else np.nan
        st.caption(f'비교 가능한 실제 입장객 {len(pairs)}개월 · 전년 대비 {growth:+.1f}%' if pd.notna(growth) else '비교 가능한 전년 동월 입장객 부족')
        if wh:
            a,b=st.columns(2);vg=a.number_input('입장객 예상 변화율 (%)',-80.,200.,0.,step=1.,key='vp_vg');usegrowth=a.checkbox('위 실제 입장객 변화율을 가정으로 적용',value=False,disabled=pd.isna(growth));sg=b.number_input('1인당 매출 예상 변화율 (%)',-80.,200.,0.,step=1.,key='vp_sg');vg=float(growth) if usegrowth and pd.notna(growth) else vg
            vp=visitor_plan(v,s,manifest,facility,wh,year,vg,sg,False,allow,cut);st.metric('시설 연간 매출 전망',money(vp['매출 전망'].sum(min_count=12)));show(vp,'visitor_forecast');st.caption('기준 입장객수 × 기준 1인당 정상 매출에 각각 변화율을 적용. 입장객 0/공란 또는 자료 미확정 월은 미산출합니다.')
        else:st.info('실제 대응 창고를 선택하면 전망을 계산합니다.')
    else:st.info('입장객 자료가 없습니다.')
elif menu=='재고수불 검증':
    st.warning('잠정 계산입니다. 기초 기준일 당일 제외·기말 당일 포함 가정, HQ 매입 가정, 폐기 창고 미확인, 이관과 이동의 중복 가능성 및 미연결 거래가 존재합니다. 발주 확정에 사용하지 마세요.')
    exclude=st.multiselect('잠정 계산에서 제외할 창고',d['warehouses'],default=[x for x in config['excluded_warehouses'] if x in d['warehouses']]);cfg={**config,'excluded_warehouses':exclude}
    if st.button('잠정 수불 계산',type='primary'):
        r=calc_cached(revision,'reconcile',(cfg,),d);st.session_state['recon']=(revision,tuple(exclude),r)
    result=st.session_state.get('recon')
    if result is not None and result[:2]==(revision,tuple(exclude)):
        r=result[2]
        if not r.empty:
            st.dataframe(r.groupby(['시작','종료'],as_index=False)[['기초','조달','반출','이동입고','이동출고','자가사용','폐기','계산기말','기말','차이']].sum(),use_container_width=True,hide_index=True)
            show(r.loc[r['차이'].abs().gt(1e-6)].sort_values('차이',key=lambda x:x.abs(),ascending=False),'reconciliation')
        else:st.info('수불에 필요한 자료가 부족합니다.')
elif menu=='데이터 품질':
    st.subheader('재고 합계 대조');show(stock_check(d),'stock_check_quality');st.subheader('파일 및 기간');show(manifest,'manifest');st.subheader('검증 경고');show(issues,'issues')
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
    st.subheader('운영 안내');st.write('V1.1.1 · 밝은 디자인 / 데이터 캐시 안정화 / 운영 검증')
    st.warning('실시간 발주, 실제 로트 추적, 확정 원가 및 자체 로그인은 제공하지 않습니다. Streamlit 비공개 앱 및 승인된 계정으로 접근을 제한하세요. AI 예측은 검토용입니다.')
