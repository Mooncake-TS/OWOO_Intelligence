from pathlib import Path
import os,json,io
import pandas as pd
import numpy as np
import altair as alt
import streamlit as st
from core.loader import ROOT,FOLDERS,signature,settings,namekey
from core.engine import prepare,purchase_prices,reconcile
from core.analytics import coverage,monthly,supplier_codes,stock_check
from core.inventory_analytics import inventory_health,sellthrough
from core.planning import planning,purchase_review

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
st.sidebar.title('OWOO Intelligence');st.sidebar.caption('THEME TEAM  /  V0.4')
root=Path(os.environ.get('OWOO_DATA_DIR',str(ROOT/'data'))).expanduser().resolve();config=settings();sig=signature(root)
@st.cache_data(show_spinner=False,max_entries=1)
def cached(path,files,config_json):
    return prepare(path,json.loads(config_json))
if st.sidebar.button('데이터 다시 읽기',use_container_width=True):cached.clear();st.rerun()
menu=st.sidebar.radio('분석 메뉴',['종합현황','거래처별 분석','상품별 분석','매장별 분석','재고 건전성','매입 후 판매율','창고이동 분석','부족상품·긴급발주','재고 재배치','매입 적절성 검토','재고수불 검증','데이터 품질','설정 및 개발계획'])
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
        st.subheader('데이터 상태');st.caption('재고 및 공급처 귀속은 별도 메뉴에서 확인합니다. 부족상품·재배치·매입 적절성은 별도 메뉴에서 조건부로 검토할 수 있습니다.')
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
elif menu=='재고 건전성':
    if stock.empty:st.info('재고 자료 없음');st.stop()
    day=st.selectbox('재고 기준일',sorted(stock['기준일'].unique(),reverse=True),format_func=lambda v:str(pd.Timestamp(v).date()))
    snapshot_note(day);window=st.selectbox('장기 미판매 검토 기준 (일)',[30,60,90,180,365],index=3)
    with st.spinner('창고별 판매 이력과 재고 대조 중…'):h=inventory_health(d,day,window)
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
    with st.spinner('기초·기말과 거래내역 대조 중…'):z,complete,unresolved=sellthrough(d,a,b)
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
        method=st.radio('수요 기준',['최근 판매속도','전년 동일 예정기간'],horizontal=True)
        st.caption('전년 동일 예정기간: 기준일 다음날부터 납기+안전+발주주기에 해당하는 기간을 1년 전으로 이동하여 비교. 최근 판매속도는 계절 변화에 취약합니다.')
        submitted=st.form_submit_button('검토 목록 계산',type='primary')
    params=(sig,json.dumps(config,ensure_ascii=False,sort_keys=True),str(day),tuple(wh),int(lead),int(safety),int(review),int(window),method)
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
    with st.spinner('기초·기말 및 거래 수불 대조 중…'):z,complete,unresolved=purchase_review(d,a,b,low,high)
    if z.empty:st.info('평가 대상 없음');st.stop()
    if not complete:st.error('거래 조회기간 불완전: 평가 유보')
    st.caption(f'미연결 거래 {unresolved:,}행 · 정상 판매율은 내부 반출 제외 · 실제 공급처별 판매 로트 미확정')
    c=st.columns(4);c[0].metric('당기 순조달 품목',n(len(z)));c[1].metric('과다 검토',n(z['평가'].eq('과다 조달 검토').sum()));c[2].metric('과소 의심',n(z['평가'].eq('과소 조달 의심').sum()));c[3].metric('판단 유보',n(z['평가'].eq('판단 유보').sum()))
    counts=z['평가'].value_counts().rename_axis('평가').reset_index(name='품목수');bar(counts,'평가','품목수')
    l,r=st.columns(2);status=l.multiselect('평가 유형',sorted(z['평가'].unique()));cat=r.selectbox('대분류',['전체']+sorted(z['대분류'].dropna().unique()) if '대분류' in z else ['전체']);z=subfilter(z,'대분류',cat)
    if status:z=z[z['평가'].isin(status)]
    st.caption('과다: 조건부 최대 판매율이 기준 이하이며 잔량 존재. 과소: 기말 0 및 정상 판매 존재(품절 확정 아님). 그 외에는 적정 발주로 확정하지 않습니다.')
    show(z.sort_values('조달',ascending=False),'purchase_review')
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
    st.subheader('개발 계획');st.write('V0.4 부족상품·조건부 발주·재배치·매입 적절성 → V0.5 LSTM/사업계획 → V1.0 권한 및 배포')
    st.warning('V0.4에는 실시간 발주, 실제 로트 추적, 원가 확정, AI 예측 및 접근 권한 인증이 아직 없습니다. 비공개 앱에서 검증 후 사용하세요.')
