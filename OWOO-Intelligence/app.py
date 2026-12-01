from pathlib import Path
import os,json,io
import pandas as pd
import numpy as np
import altair as alt
import streamlit as st
from core.loader import ROOT,FOLDERS,signature,settings,namekey
from core.engine import prepare,purchase_prices,reconcile
from core.analytics import coverage,monthly,supplier_codes,stock_check

st.set_page_config(page_title='OWOO Intelligence',page_icon='📊',layout='wide')
BLUE='#2864a3'; PALE='#a9c3df'; NAVY='#173653'
st.markdown('''<style>
.stApp {background:#f4f7fb;color:#203249} .block-container{padding:2.2rem 2.6rem 3rem;max-width:1700px}
[data-testid="stSidebar"]{background:#173653;color:#f5f8fc} [data-testid="stSidebar"] :is(h1,h2,h3,p,label,small,span){color:#f5f8fc!important}
[data-testid="stSidebar"] [data-baseweb="select"] span{color:#203249!important}
[data-testid="stSidebar"] button{background:#fff;color:#173653;border:0} [data-testid="stSidebar"] button p{color:#173653!important}
[data-testid="stMetric"]{background:#fff;border:1px solid #dce5ef;border-top:3px solid #2864a3;padding:16px 18px;border-radius:2px}
[data-testid="stMetricValue"]{color:#245789;font-size:1.8rem} [data-testid="stMetricLabel"]{color:#63758c}
[data-testid="stDataFrame"], [data-testid="stVegaLiteChart"]{background:#fff;border-radius:2px}
h1,h2,h3{color:#173653} .stCaption{color:#687b90}
</style>''',unsafe_allow_html=True)
st.sidebar.title('OWOO Intelligence');st.sidebar.caption('THEME TEAM  /  V0.2')
root=Path(os.environ.get('OWOO_DATA_DIR',str(ROOT/'data'))).expanduser().resolve();config=settings();sig=signature(root)
@st.cache_data(show_spinner=False,max_entries=1)
def cached(path,files,config_json):
    return prepare(path,json.loads(config_json))
if st.sidebar.button('데이터 다시 읽기',use_container_width=True):cached.clear();st.rerun()
menu=st.sidebar.radio('분석 메뉴',['종합현황','거래처별 분석','상품별 분석','매장별 분석','재고수불 검증','데이터 품질','설정 및 개발계획'])
st.sidebar.caption('원본 읽기 전용 · 내부 조달/반출 분리')
st.title(menu)
if not sig:st.warning('data 폴더에 원본 파일을 넣어주세요.');st.code('\n'.join(f'data/{x}/' for x in FOLDERS.values()));st.stop()
try:
    with st.spinner('자료 읽기 및 상품 연결 중… 최초 실행 시 전체 파일을 검사합니다.'):
        d=cached(str(root),sig,json.dumps(config,ensure_ascii=False,sort_keys=True))
except Exception as e:st.error(f'데이터 엔진 오류: {e}');st.stop()
issues=d['issues'];manifest=d['manifest'];p=d['purchase'];s=d['sales'];stock=d['stock'];m=d['master']
if not issues.empty and issues['상태'].eq('오류').any():st.warning('파일 오류 또는 기간 중복이 있습니다. 데이터 품질 메뉴를 확인하세요. 현재 결과는 부분 자료일 수 있습니다.')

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

def safe_export(x):
    x=x.copy()
    for c in x.select_dtypes(include=['object','string']).columns:x[c]=x[c].map(lambda v:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v)
    return x

def show(x,key,limit=2000):
    if x.empty:st.info('조회 가능한 자료가 없습니다.');return
    st.caption(f'{len(x):,}행 · 화면 최대 {limit:,}행 / 다운로드 전체')
    formats={c:st.column_config.NumberColumn(format='localized') for c in x.select_dtypes(include='number').columns}
    st.dataframe(x.head(limit),use_container_width=True,hide_index=True,column_config=formats)
    a,b=st.columns(2)
    a.download_button('CSV 다운로드',safe_export(x).to_csv(index=False).encode('utf-8-sig'),file_name=f'{key}.csv',mime='text/csv',key=key+'csv')
    # XLSX serialization only on request to avoid redoing large exports each rerun.
    if b.button('엑셀 파일 준비',key=key+'make'):
        buf=io.BytesIO();safe_export(x).to_excel(buf,index=False,engine='openpyxl');st.download_button('XLSX 다운로드',buf.getvalue(),file_name=f'{key}.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key=key+'xlsx')

def bar(x,cat,field='공급가액',top=12):
    if x.empty:return
    z=x.head(top).copy();z['표시값']=z[field]/1e8 if field=='공급가액' else z[field]
    st.altair_chart(alt.Chart(z).mark_bar(color=BLUE).encode(y=alt.Y(f'{cat}:N',sort='-x',title=None),x=alt.X('표시값:Q',title='억원' if field=='공급가액' else '수량'),tooltip=[cat,alt.Tooltip('표시값:Q',format=',.2f')]).properties(height=max(180,min(350,28*len(z)))),use_container_width=True)

def trend(x,kind,a,b,title):
    st.markdown('**'+title+'**');z=monthly(x,manifest,kind,a,b,blocked=('purchase' if kind=='매입현황' else 'sales') in d['blocked']);z['억원']=z['금액']/1e8
    st.altair_chart(alt.Chart(z).mark_bar(color=BLUE).encode(x=alt.X('월:O',title=None,axis=alt.Axis(labelAngle=-45)),y=alt.Y('억원:Q',title='억원'),tooltip=['월','상태',alt.Tooltip('억원:Q',format=',.2f')]).properties(height=250),use_container_width=True)
    miss=z.loc[z['상태'].ne('완전 조회'),'월'].tolist()
    if miss:st.caption('미등록/불완전 월 (그래프 공란): '+', '.join(miss))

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
    if dates.empty:st.warning('거래자료 없음');st.stop()
    lo,hi=dates.min().date(),dates.max().date();years=list(range(hi.year,lo.year-1,-1))
    c=st.columns([1,1,2]);yr=c[0].selectbox('분석연도',years+['전체']);period=c[1].selectbox('기간',['공통 실적 기간','전체 기간','1~6월','7~8월','9~12월','직접 지정'] if yr!='전체' else ['전체 기간','직접 지정'])
    if yr=='전체':a,b=lo,hi
    else:
        mm={'1~6월':(1,6),'7~8월':(7,8),'9~12월':(9,12)}.get(period,(1,12));a=max(lo,pd.Timestamp(yr,mm[0],1).date());b=min(hi,(pd.Timestamp(yr,mm[1],1)+pd.offsets.MonthEnd(0)).date())
    if period=='공통 실적 기간':
        complete=[q for q in pd.period_range(a,b,freq='M') if coverage(manifest,'매입현황',q.start_time,q.end_time.normalize()) and coverage(manifest,'판매현황',q.start_time,q.end_time.normalize())]
        if complete:b=min(b,complete[-1].end_time.date())
    if a>b:st.info('선택한 기간의 자료가 없습니다.');st.stop()
    if period=='직접 지정':
        dr=c[2].date_input('조회기간',(a,b),min_value=lo,max_value=hi)
        if len(dr)!=2:st.stop()
        a,b=dr
    else:c[2].caption(f'조회기간: {a} ~ {b}')
    return a,b

if menu in ['종합현황','거래처별 분석','상품별 분석','매장별 분석']:
    a,b=choose_period();pp=tx(p,a,b);ss=external(tx(s,a,b));cat=st.selectbox('대분류',['전체']+sorted(set(m.get('대분류',[]))-{'' ,'전체'}));subopts=sorted(set(subfilter(m,'대분류',cat).get('소분류',[]))-{'' ,'전체'});sub=st.selectbox('소분류',['전체']+subopts)
    def cf(x):return subfilter(subfilter(x,'대분류',cat),'소분류',sub)
    pp,ss=cf(pp),cf(ss);st.caption('공급가액(VAT 제외) · 정상 매출은 내부 반출 제외 · 조달은 내부 입고 포함')
    for kind in ('매입현황','판매현황'):
        if not coverage(manifest,kind,a,b) or ('purchase' if kind=='매입현황' else 'sales') in d['blocked']:st.warning(f'{kind}: 선택 기간에 미등록/불완전 조회 구간이 있습니다. 표시 합계는 확보 자료만의 실적입니다.')
    if menu=='종합현황':
        prev_a=pd.Timestamp(a)-pd.DateOffset(years=1);prev_b=pd.Timestamp(b)-pd.DateOffset(years=1)
        ps=cf(external(tx(s,prev_a,prev_b)));prior=amount(ps);current=amount(ss)
        ok=coverage(manifest,'판매현황',a,b) and coverage(manifest,'판매현황',prev_a,prev_b) and 'sales' not in d['blocked']
        delta=f'{(current/prior-1)*100:+.1f}%' if ok and pd.notna(prior) and prior>0 and pd.notna(current) else None
        c=st.columns(4);c[0].metric('외부 정상 매출',money(current),delta);c[1].metric('전체 조달액',money(amount(pp)));c[2].metric('외부 직접 매입',money(amount(external(pp))));c[3].metric('내부 조달',money(amount(internal(pp))))
        st.caption('전년 동기 증감률은 두 기간의 조회범위가 모두 완전한 경우만 표시')
        left,right=st.columns(2)
        with left:trend(ss,'판매현황',a,b,'월별 정상 매출')
        with right:trend(pp,'매입현황',a,b,'월별 전체 조달')
        if ok:
            q=monthly(ss,manifest,'판매현황',a,b);r=monthly(ps,manifest,'판매현황',prev_a,prev_b);q['구분']='선택기간';r['구분']='전년 동기';q['순서']=range(len(q));r['순서']=range(len(r));z=pd.concat([q,r]);z['억원']=z['금액']/1e8
            st.subheader('동일 기간 매출 비교');st.altair_chart(alt.Chart(z).mark_bar().encode(x=alt.X('순서:O',title='기간 내 월 순서',axis=alt.Axis(labelExpr='datum.value + 1')),xOffset='구분:N',y='억원:Q',color=alt.Color('구분:N',scale=alt.Scale(domain=['전년 동기','선택기간'],range=[PALE,BLUE])),tooltip=['월','구분','억원']).properties(height=270),use_container_width=True)
        l,r=st.columns(2)
        with l:
            st.subheader('상품군별 매출');bar(group(ss,['대분류']),'대분류')
        with r:
            st.subheader('매장·창고별 매출 TOP 10');bar(group(ss,['창고명']),'창고명',top=10)
        st.subheader('데이터 상태');st.caption('재고 및 공급처 귀속은 별도 메뉴에서 확인합니다. 긴급발주·소진율은 범위 확정 및 후속 개발 전까지 제공하지 않습니다.')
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
            h=group(y,['COLOR','SIZE'],'수량');st.subheader('색상 × 사이즈 판매량');st.altair_chart(alt.Chart(h).mark_rect().encode(x='SIZE:N',y='COLOR:N',color=alt.Color('수량:Q',scale=alt.Scale(scheme='blues')),tooltip=['COLOR','SIZE','수량']).properties(height=min(500,max(180,h['COLOR'].nunique()*25))),use_container_width=True)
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
    st.subheader('개발 계획');st.write('V0.2 거래처·상품·매장 분석 확대 → V0.3 판매속도·재고 → V0.4 발주·재배치 → V0.5 LSTM/사업계획 → V1.0 권한 및 배포')
    st.warning('V0.2에는 실시간 발주, 실제 로트 추적, 원가 확정, AI 예측 및 접근 권한 인증이 아직 없습니다. 비공개 앱에서 검증 후 사용하세요.')
