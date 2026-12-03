"""Executive visual dashboard, isolated from the existing two tabs."""
import html
import numpy as np
import pandas as pd
import altair as alt
import streamlit as st
from .swimwear import store_options
from .store_performance import mapping_options,growth
from .flow_view import display_chart, chart_domain, horizontal_bar, won, qty

BLUE='#3978CF'; PALE='#B8CCE6'; TEAL='#258B80'; RED='#C65F62'; INK='#24354B'; MUTED='#64748B'

def fmt(v,unit):
    if pd.isna(v):return '—'
    if unit=='%':return f'{v:+.1%}'
    if unit=='명':return f'{v:,.0f}명'
    if unit=='개':return qty(v)
    return won(v)

def tiles(items):
    parts=[]
    for name,value,sub,color in items:
        parts.append(f'<div style="flex:1 1 195px;min-width:0;background:white;border:1px solid #E1E7EF;border-top:4px solid {color};border-radius:9px;padding:16px 19px;box-sizing:border-box"><div style="font-size:14px;color:{MUTED};font-weight:650">{html.escape(name)}</div><div style="font-size:clamp(20px,2.2vw,32px);color:{INK};font-weight:800;overflow-wrap:anywhere;margin:8px 0">{html.escape(value)}</div><div style="font-size:12px;color:{MUTED};line-height:1.5">{html.escape(sub)}</div></div>')
    st.markdown('<div style="display:flex;gap:12px;flex-wrap:wrap;margin:8px 0 16px">'+''.join(parts)+'</div>',unsafe_allow_html=True)

def compare_monthly(frame,field,prior_field,title,unit):
    if frame.empty:return
    # sum only valid cells; preserve missing period; visitor observations are
    # intentionally restricted to exact matched scope for the efficiency trend.
    order=frame['월'].drop_duplicates().tolist();z=frame[['월',field,prior_field]].copy()
    z=z.melt(id_vars='월',value_vars=[field,prior_field],var_name='구분',value_name='값');z['구분']=z['구분'].map({field:'선택기간',prior_field:'전년 동월'});z=z.dropna(subset=['값']);z['레이블']=z['값'].map(lambda v:fmt(v,unit))
    if z.empty:st.info('표시 가능한 월별 자료가 없습니다.');return
    scale=alt.Scale(domain=chart_domain(z['값'],vertical=True));base=alt.Chart(z).encode(x=alt.X('월:O',scale=alt.Scale(domain=order),title=None,axis=alt.Axis(labelAngle=-35)),xOffset=alt.XOffset('구분:N',sort=['전년 동월','선택기간']),y=alt.Y('값:Q',scale=scale,title=unit,axis=alt.Axis(format=',.0f')),color=alt.Color('구분:N',scale=alt.Scale(domain=['전년 동월','선택기간'],range=[PALE,BLUE]),title=None,legend=alt.Legend(orient='top')),tooltip=['월','구분','레이블'])
    bar=base.mark_bar(cornerRadiusEnd=2);pos=base.transform_filter(alt.datum['값']>=0).mark_text(dy=-8,angle=315 if unit=='원' or len(order)>12 else 0,fontSize=12,fontWeight='bold').encode(text='레이블:N',color=alt.value(INK));neg=base.transform_filter(alt.datum['값']<0).mark_text(dy=10,fontSize=11).encode(text='레이블:N',color=alt.value(INK));display_chart((bar+pos+neg).properties(height=420,title=title))

def bars(frame,key,field,title,unit='원',top=None):
    z=frame.loc[frame[field].notna()].sort_values(field,ascending=False).copy()
    if top is not None:z=z.head(top)
    if z.empty:st.info('비교 가능한 자료가 없습니다.');return
    z['레이블']=z[field].map(lambda x:fmt(x,unit));z['색']=np.where(z[field]<0,RED,BLUE);order=z[key].tolist();domain=chart_domain(z[field]);base=alt.Chart(z).encode(y=alt.Y(f'{key}:N',sort=order,title=None,axis=alt.Axis(labelLimit=350)),x=alt.X(f'{field}:Q',scale=alt.Scale(domain=domain),title=unit,axis=alt.Axis(format='.0%' if unit=='%' else ',.0f')),tooltip=[key,'레이블']);bar=base.mark_bar(cornerRadiusEnd=3).encode(color=alt.Color('색:N',scale=None,legend=None));pos=base.transform_filter(alt.datum[field]>=0).mark_text(align='left',dx=5,color=INK,fontSize=13,fontWeight='bold').encode(text='레이블:N');neg=base.transform_filter(alt.datum[field]<0).mark_text(align='right',dx=-5,color=INK,fontSize=13,fontWeight='bold').encode(text='레이블:N');display_chart((bar+pos+neg).properties(height=max(165,len(z)*39),title=title))

def full_total(r):
    t,p=r['total'],r['prior'];ef=r['efficiency'];ok=r['complete'] and r['prior_complete'] and (not r['strict'] or (not r['missing']['공급가액'] and not r['prior_missing']['공급가액']));g=growth(t['공급가액'],p['공급가액']) if ok else np.nan
    tiles([('전체 매장 매출',won(t['공급가액']),f'전년 동기 {won(p["공급가액"])} · {fmt(g,"%")}',BLUE),('전체 판매수량',qty(t['수량']),f'전년 {qty(p["수량"])} · 사탕 제외 설정 반영',BLUE),('평균 판매단가',won(t['평균판매단가']),'수량·금액 확인된 동일 품목 기준',TEAL),('비교 가능 입장객',fmt(ef['입장객'],'명'),f'{ef["효율개월"]:,} 매장·월 · 매출 대응 범위',TEAL),('입장객 1인당 매출',won(ef['1인당 매출']),f'대응 매출 {won(ef["대응매출"])}',TEAL)])

def bridge(e):
    if not e['비교개월']:st.info('입장객과 매출이 모두 확인되는 전년 동월 비교 자료가 없습니다.');return
    st.caption(f'동일 매장·동일 월 비교 · {e["비교매장"]}개 매장 / {e["비교개월"]} 매장·월 · 잠정 비교 {e["비교잠정개월"]} 매장·월 · 전체 매출 증감과 범위가 다를 수 있음')
    tiles([('전년 입장객',fmt(e['비교전년입장객'],'명'),'비교 가능한 월만',PALE),('금년 입장객',fmt(e['비교금년입장객'],'명'),fmt(e['입장객증감률'],'%'),BLUE),('전년 1인당 매출',won(e['비교전년단가']),'같은 범위',PALE),('금년 1인당 매출',won(e['비교금년단가']),fmt(e['효율증감률'],'%'),TEAL)])
    a=e['비교전년매출'];t=e['입장객효과'];y=e['판매효율효과'];b=e['비교금년매출'];steps=['전년 매출','입장객 변화','판매 효율 변화','금년 매출'];ends=[a,a+t,b,b];starts=[0,a,a+t,0];values=[a,t,y,b]
    z=pd.DataFrame({'단계':steps,'하단':[min(s,k) for s,k in zip(starts,ends)],'상단':[max(s,k) for s,k in zip(starts,ends)],'끝':ends,'값':values,'색':[PALE,TEAL if t>=0 else RED,TEAL if y>=0 else RED,BLUE],'레이블':[won(a),f'{t:+,.0f}원',f'{y:+,.0f}원',won(b)]});scale=alt.Scale(domain=chart_domain(pd.concat([z['하단'],z['상단']]),vertical=True));x=alt.X('단계:N',sort=steps,title=None,axis=alt.Axis(labelAngle=0));base=alt.Chart(z).encode(x=x,tooltip=['단계','레이블']);bar=base.mark_bar(size=80,cornerRadiusEnd=3).encode(y=alt.Y('하단:Q',scale=scale,title='금액(원)',axis=alt.Axis(format=',.0f')),y2=alt.Y2('상단'),color=alt.Color('색:N',scale=None,legend=None));label=base.mark_text(dy=-10,fontSize=13,fontWeight='bold',color=INK).encode(y=alt.Y('상단:Q',scale=scale),text='레이블:N');display_chart((bar+label).properties(height=340,title='매출 변화는 어디에서 왔나요?'))
    st.caption(f'비교 매출 증감 {e["매출증감"]:+,.0f}원 = 입장객 변화 효과 {t:+,.0f}원 + 판매 효율 변화 효과 {y:+,.0f}원. 수학적 분해이며 원인이나 인과관계 확정은 아닙니다. 전체 합산 효율에는 매장별 방문 구성 변화도 포함됩니다.')

def category_mix(z,field='공급가액'):
    z=z.loc[z[field].notna()].sort_values(field,ascending=False).copy()
    if z.empty:st.info('상품군 자료가 없습니다.');return
    total=z[field].sum();z['비중']=z[field]/total if total>0 and z[field].ge(0).all() else np.nan
    # A full-width rank chart keeps every category visible, including unclassified.
    bars(z,'대분류',field,'상품군별 '+('매출' if field=='공급가액' else '판매수량'),'원' if field=='공급가액' else '개')
    top=z.head(6);parts=[]
    for _,r in top.iterrows():
        parts.append((str(r['대분류']),fmt(r[field],'원' if field=='공급가액' else '개'),f'전체 비중 {r["비중"]:.1%}' if pd.notna(r['비중']) else '구성비 미산출',BLUE))
    if parts:tiles(parts)

def product_rank(z,field):
    z=z.loc[z[field].gt(0)].sort_values(field,ascending=False).head(10);unit='원' if field=='공급가액' else '개';other='수량' if field=='공급가액' else '공급가액';ou='개' if unit=='원' else '원'
    if z.empty:st.info('인기 상품 자료가 없습니다.');return
    mx=float(z[field].max());parts=[]
    for i,(_,r) in enumerate(z.iterrows(),1):
        label=html.escape(str(r['상품']));cat=html.escape(str(r['대분류']));parts.append(f'<div style="margin:13px 0"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;color:{INK};font-weight:650"><span>{i:02d}　{label} <small style="color:{MUTED}">· {cat}</small></span><span>{fmt(r[field],unit)} / <small>{fmt(r[other],ou)}</small></span></div><div style="height:18px;background:#F0F4F9;border-radius:4px;margin-top:7px"><div style="height:18px;background:{BLUE};border-radius:4px;width:{r[field]/mx*100:.5f}%"></div></div></div>')
    st.markdown('<div style="background:white;border:1px solid #E1E7EF;padding:10px 22px;border-radius:10px">'+''.join(parts)+'</div>',unsafe_allow_html=True)
    st.caption('모델번호 기준 · 색상/사이즈 합산 · 반품 차감 · 모델 미확정 상품은 순위 제외')

def monthly_aggregate(m):
    out=[]
    for month,g in m.groupby('월',sort=True):
        cur=g['효율가능'];both=cur&g['전년효율가능'];v=g.loc[both,'입장객'].sum(min_count=1);pv=g.loc[both,'전년입장객'].sum(min_count=1);r=g.loc[both,'매출'].sum(min_count=1);pr=g.loc[both,'전년매출'].sum(min_count=1)
        out.append({'월':month,'매출':g['매출'].sum(min_count=1),'전년매출':g['전년매출'].sum(min_count=1),'입장객':v,'전년입장객':pv,'1인당 매출':r/v if pd.notna(v) and v>0 else np.nan,'전년1인당 매출':pr/pv if pd.notna(pv) and pv>0 else np.nan,'비교매장':int(both.sum())})
    return pd.DataFrame(out)

def render(d,cfg,revision,cache):
    st.caption('STORE PERFORMANCE / 매출 규모 → 방문 수요 → 판매 효율 → 상품 구성')
    opts=store_options(d,cfg);s=d['sales'];mf=d['manifest']
    if not opts or s.empty:st.info('판매창고 자료가 없습니다.');return
    spans=mf.loc[mf['자료'].eq('판매현황')&mf['상태'].eq('읽음'),['조회시작','조회종료']].apply(pd.to_datetime,errors='coerce').dropna();dates=s['거래일'].dropna();lo=min(dates.min(),spans['조회시작'].min()) if len(spans) else dates.min();hi=max(dates.max(),spans['조회종료'].max()) if len(spans) else dates.max()
    if pd.isna(lo) or pd.isna(hi):st.info('조회기간을 확인할 수 없습니다.');return
    c=st.columns([2,1]);dr=c[0].date_input('조회기간',(max(lo,pd.Timestamp(hi.year,1,1)).date(),hi.date()),min_value=lo.date(),max_value=hi.date(),key='storeperf_period');exclude=c[1].toggle('판매수량 사탕 제외',value=True,key='storeperf_candy')
    with st.expander('매장 범위 및 입장객 연결 설정'):
        strict=st.checkbox('금액 누락 월은 판매 효율·성장률 비교에서 제외',value=False,key='storeperf_strict');stores=st.multiselect('포함할 매장(판매창고)',opts,default=opts,key='storeperf_stores');defaults=mapping_options(d,cfg,opts);facilities=sorted(set(d['visitors']['시설명'])) if not d['visitors'].empty else [];pairs={}
        for shop in stores:
            choices=['연결 안 함',*facilities];sel=st.selectbox(shop,choices,index=choices.index(defaults[shop]) if defaults.get(shop) in choices else 0,key='storeperf_map_'+shop)
            if sel!='연결 안 함':pairs[shop]=sel
        st.caption('명칭 대응은 기본 제안이며 영업 범위 확인 필요. 영종도 수피와 스플래시베이는 별개로 유지. 동일 시설 중복 연결 시 두 매장 모두 효율 계산에서 제외.')
    if len(dr)!=2 or not stores:st.info('기간과 매장을 선택하세요.');return
    with st.spinner('매장별 종합 실적 계산 중…'):r=cache(revision,str(dr[0]),str(dr[1]),tuple(stores),exclude,tuple(sorted(pairs.items())),strict,d,cfg)
    st.caption(f'{dr[0]} ~ {dr[1]} · {len(stores)}개 판매창고 · 판매금액 VAT 포함 · 반품 차감 · 본사 및 내부 반출 제외 · 사탕 매출 포함 · 김해롯데 자판기 2026년 1~11월 확정액 포함 · 이전 연도 확정액 미제공')
    st.subheader('01. 전체 매장 실적 Summary');full_total(r);
    if r.get('vending') is not None:st.caption(f"김해롯데 자판기 확정매출 {won(r['vending'])} · 2026년 1~11월 확정액 · 수량 제외 · 2025년 확정액 미제공")
    st.caption(f'사탕 제외 대상 원수량 {qty(r["candy_qty"])} · 막대사탕, 솜사탕, 롤리폴리 중량캔디 및 소분류 사탕 · 수량 제외 설정 {"켜짐" if exclude else "꺼짐"}')
    if not r['complete'] or not r['prior_complete'] or any(r['missing'].values()) or any(r['prior_missing'].values()):st.warning(f'자료 상태: 금년 금액 누락 {r["missing"]["공급가액"]:,}행 / 전년 {r["prior_missing"]["공급가액"]:,}행 · 금액 및 증감률은 확보 실적 기준 잠정치. 누락 금액은 0원으로 채우지 않음. 미등록 월은 공란.')
    st.caption('입장객 1인당 매출은 실제 구매자 객단가가 아닙니다. 월 전체 판매자료와 양수 입장객이 확보된 매장·월의 관측 매출 ÷ 입장객수입니다. 일부 금액 누락 월은 기본 잠정 포함하며 설정에서 제외할 수 있습니다. 판매가 관측되지 않는 월은 운영 상태 확인 전 효율 계산에서 제외합니다.')
    m=monthly_aggregate(r['monthly']);st.subheader('02. 월별 매출과 입장객 흐름');compare_monthly(m,'매출','전년매출','월별 매출 전년 비교','원');compare_monthly(m,'입장객','전년입장객','월별 입장객 · 동일 비교 가능 매장','명');compare_monthly(m,'1인당 매출','전년1인당 매출','월별 1인당 매출 · 동일 비교 가능 매장','원');st.caption('입장객·효율 월별 그래프는 두 해 모두 조건을 충족한 매장만 반영. 월마다 비교 매장 수가 달라질 수 있습니다.')
    st.subheader('03. 어느 매장이 잘 팔았나요?');z=r['stores'];active=z.loc[z['기록수'].gt(0)];bars(active,'매장','공급가액','매장별 매출 순위');bars(active,'매장','수량','매장별 판매수량','개');ranked=z.assign(표시매장=z['매장']+np.where(z['금액누락'].gt(0)|z['전년금액누락'].gt(0),' *',''));bars(ranked,'표시매장','매출증감률','전년 동기 매출 성장률 (* 잠정)','%');erank=z.assign(표시매장=z['매장']+' · '+z['효율개월'].astype(str)+'개월'+np.where(z['효율잠정개월'].gt(0),' *',''));bars(erank,'표시매장','1인당 매출','입장객 1인당 매출 순위 (* 잠정)');st.caption('매출 순위는 선택기간 거래 기록이 있는 매장 기준. 효율 순위는 매장마다 산정 가능 월이 다르고 일부 금액 누락 월은 잠정치입니다. 상세 분석에서 확인하세요.')
    notmapped=[k for k in stores if k not in r['mapping']];excluded=z.loc[z['효율개월'].eq(0),'매장'].tolist();st.caption('입장객 미연결: '+(', '.join(notmapped) or '없음')+' · 효율 미산출: '+(', '.join(excluded) or '없음'))
    st.subheader('04. 매출 증감의 구성');bridge(r['efficiency']);bars(z,'매장','입장객증감률','매장별 입장객 증감률 · 비교 가능 월','%');bars(z,'매장','효율증감률','매장별 1인당 매출 증감률 · 비교 가능 월','%')
    st.subheader('05. 전체 매장 상품군 및 인기 상품');unit=st.radio('상품 분석 기준',['판매금액','판매수량'],horizontal=True,key='storeperf_product_unit');field='공급가액' if unit=='판매금액' else '수량';category_mix(r['categories'],field);product_rank(r['products'],field)
    st.divider();st.header('06. 개별 매장 상세 분석');rank=z.sort_values('공급가액',ascending=False)['매장'].tolist();shop=st.selectbox('매장 선택',rank,key='storeperf_detail');v=r['detail'][shop];ef=v['efficiency'];ct=v['total'];pt=v['prior'];tiles([('매출',won(ct['공급가액']),f'전년 {won(pt["공급가액"])} · {fmt(v["yoy"],"%")} ',BLUE),('판매수량',qty(ct['수량']),f'전년 {qty(pt["수량"])}',BLUE),('평균 판매단가',won(ct['평균판매단가']),'동일 품목 범위',TEAL),('대응 입장객',fmt(ef['입장객'],'명'),f'{ef["효율개월"]}개월 · {r["mapping"].get(shop,"미연결")}',TEAL),('1인당 매출',won(ef['1인당 매출']),f'대응 매출 {won(ef["대응매출"])}',TEAL)])
    if v['missing']['공급가액'] or v['prior_missing']['공급가액']:st.caption(f'금액 누락 금년 {v["missing"]["공급가액"]}행 / 전년 {v["prior_missing"]["공급가액"]}행 · 잠정 실적')
    if not v['rows'] or not v['prior_rows']:st.caption('한쪽 기간에 판매기록이 없으므로 신규/휴점 여부를 단정하지 않고 성장률을 표시하지 않습니다.')
    compare_monthly(v['monthly'],'매출','전년매출','월별 매출 전년 비교','원');compare_monthly(v['monthly'],'입장객','전년입장객','월별 입장객 전년 비교','명');compare_monthly(v['monthly'],'1인당 매출','전년1인당 매출','월별 1인당 매출 전년 비교','원');bridge(ef)
    st.subheader('이 매장에서는 어떤 상품이 잘 팔렸나요?');category_mix(v['categories'],field);bars(v['categories'],'대분류','증감금액','상품군별 매출 증감금액','원');product_rank(v['products'],field)
    st.caption(f'전체 미분류 판매 {r["unclassified"]:,}행 · 모델 식별 불가 {r["unranked"]:,}행 · 매출에는 포함. 방문수요와 판매 효율의 변화는 동일 범위의 수학적 분해이며 실제 구매전환율을 의미하지 않습니다.')
