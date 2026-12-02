"""Purchase review dashboard. Visuals use observed figures and separately identified scenarios."""
import html
import numpy as np
import pandas as pd
import altair as alt
import streamlit as st
from .flow_view import display_chart, chart_domain, won, qty
from .store_performance_view import tiles, bars
from .purchase_adequacy import STATUS

BLUE='#3978CF'; PALE='#A9C4E5'; TEAL='#359D8C'; GOLD='#D99B43'; RED='#C65F62'; GRAY='#A9B5C5'; INK='#24354B'; MUTED='#64748B'
COLORS=dict(zip(STATUS,[TEAL,GOLD,RED,GRAY]))

def fmt(x,unit='개'):
    if pd.isna(x):return '—'
    if unit=='원':return won(x)
    if unit=='%':return f'{x:.1%}'
    if unit=='±%':return f'{x:+.1%}'
    return qty(x)

def date(x):return str(pd.Timestamp(x).date()) if pd.notna(x) else '미등록'
def total(z,k):return z[k].sum(min_count=1)
def esc(x):return html.escape(str(x))

def grouped_bars(z,key,fields,unit='개',sort=None,top=None):
    """Full-width labeled bars; labels wrap rather than ellipsize. Negative values have signed labels."""
    z=z.copy()
    if sort:z=z.sort_values(sort,ascending=False,na_position='last')
    if top:z=z.head(top)
    if z.empty:st.info('표시 가능한 자료가 없습니다.');return
    vals=z[[f for f,_,_ in fields]].to_numpy(dtype=float);mx=np.nanmax(np.abs(vals)) if np.isfinite(vals).any() else 1;mx=max(float(mx),1)
    out=[]
    for _,r in z.iterrows():
        rows=[]
        for f,l,c in fields:
            v=r[f];w=100*abs(v)/mx if pd.notna(v) else 0;cl=RED if pd.notna(v) and v<0 else c
            rows.append(f'<div style="display:grid;grid-template-columns:minmax(54px,100px) minmax(40px,1fr) minmax(112px,auto);align-items:center;gap:10px;margin:5px 0"><span style="color:{MUTED};font-size:13px">{esc(l)}</span><div style="background:#F0F4F9;height:16px;border-radius:3px"><div style="background:{cl};width:{w:.5f}%;height:16px;border-radius:3px"></div></div><span style="text-align:right;color:{INK};font-size:14px;font-weight:650">{esc(fmt(v,unit))}</span></div>')
        out.append(f'<div style="padding:12px 0;border-bottom:1px solid #EDF1F5"><div style="font-size:15px;font-weight:700;color:{INK};overflow-wrap:anywhere;margin-bottom:7px">{esc(r[key])}</div>{"".join(rows)}</div>')
    st.markdown('<div style="background:white;border:1px solid #E1E7EF;border-radius:9px;padding:8px 20px">'+''.join(out)+'</div>',unsafe_allow_html=True)
    if np.any(vals<0):st.caption('음수는 반품·재고 이상 등에 따른 관측값이며 막대 길이는 절대값입니다.')

def status_summary(c):
    counts=c['참고평가'].value_counts();n=len(c)
    if not n:return
    seg=''.join(f'<div style="width:{counts.get(k,0)/n*100:.6f}%;background:{COLORS[k]};height:28px"></div>' for k in STATUS)
    st.markdown(f'<div style="display:flex;overflow:hidden;border-radius:5px;background:#EEF2F7;margin:12px 0">{seg}</div>',unsafe_allow_html=True)
    tiles([(k,f'{counts.get(k,0):,}개 상품군','관측자료 참고 시나리오' if k!='판단 보류' else '수요·재고 산출 불가',COLORS[k]) for k in STATUS])

def risk_chart(c):
    z=c.loc[c['재고비율'].notna()].copy().sort_values('재고비율',ascending=False)
    if z.empty:st.info('목표재고와 비교할 수 있는 상품군이 없습니다.');return
    z['레이블']=z['재고비율'].map(lambda x:f'{x:.1%}');z['색']=z['참고평가'].map(COLORS);z['표시']=z['대분류']+np.where(z['평가'].eq('판단 보류'),' *','')
    base=alt.Chart(z).encode(y=alt.Y('표시:N',sort=z['표시'].tolist(),title=None,axis=alt.Axis(labelLimit=400)),x=alt.X('재고비율:Q',title='목표재고 대비 (%)',axis=alt.Axis(format='.0%'),scale=alt.Scale(domain=[0,max(1.45,float(z['재고비율'].max())*1.24)])),tooltip=['대분류','평가','참고평가','레이블',alt.Tooltip('재고수량:Q',format=',.0f'),alt.Tooltip('목표재고:Q',format=',.0f')]);bar=base.mark_bar(cornerRadiusEnd=3).encode(color=alt.Color('색:N',scale=None,legend=None));label=base.mark_text(align='left',dx=6,fontWeight='bold',fontSize=13,color=INK).encode(text='레이블:N');rule=alt.Chart(pd.DataFrame({'기준':[1]})).mark_rule(color=TEAL,strokeDash=[5,4],strokeWidth=2).encode(x='기준:Q');display_chart((bar+rule+label).properties(height=max(200,len(z)*37)))
    st.caption('점선 = 목표 100% · 색상 = 참고 시나리오, * = 엄격한 자료 검증 기준 판단 보류 · 범위 밖 또는 수요 미관측 항목은 별도 보류합니다.')

def flow(r,c,cat):
    f=r['flow'];f=f.loc[f['대분류'].eq(cat)] if not f.empty else f
    if f.empty:st.info('기초와 기말 스냅샷이 모두 있는 구간이 없어 수불 흐름을 연결할 수 없습니다.');return
    v=f.iloc[0];steps=[('기초재고',v['기초'],PALE,'+'),('매입',v['매입'],BLUE,'−'),('판매',v['판매'],BLUE,'−'),('기타 반출',v['기타반출'],GRAY,'='),('계산재고',v['계산재고'],TEAL,None)]
    parts=[]
    for name,value,col,op in steps:
        parts.append(f'<div style="flex:1 1 125px;background:white;border:1px solid #E1E7EF;border-top:4px solid {col};padding:14px 12px;border-radius:7px;text-align:center;min-width:0"><div style="font-size:13px;color:{MUTED}">{name}</div><div style="font-size:clamp(17px,1.6vw,25px);font-weight:750;color:{INK};overflow-wrap:anywhere;margin-top:7px">{esc(qty(value))}</div></div>')
        if op:parts.append(f'<div style="align-self:center;font-size:24px;color:{MUTED};font-weight:bold">{op}</div>')
    st.markdown('<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:stretch;margin:10px 0">'+''.join(parts)+'</div>',unsafe_allow_html=True)
    tiles([('실제 전산재고',qty(v['전산재고']),date(r['day']),TEAL),('수불 차이',qty(v['수불차이']),'전산재고 − 계산재고',GOLD)])
    st.caption(f'재고 수불 구간: {date(r["opening"])} 스냅샷 이후 ~ {date(r["day"])}. 조회기간과 다를 수 있음. 기타 반출 = 내부 판매·자가사용·폐기. 창고 범위와 이동경계에 따라 수불 차이가 발생할 수 있습니다. 스냅샷은 일 마감으로 가정하며 실제 시각 확인 필요.')
    if not v['완전']:st.warning('수불 자료 기간 누락 또는 스냅샷 창고 범위 변경으로 계산재고와 차이는 표시하지 않습니다. 매입·판매·반출은 확보 실적입니다.')

def monthly(z):
    if z.empty:return
    order=z['월'].tolist()
    for unit,fields in [('개',['매입수량','판매수량']),('원',['매입금액','판매금액'])]:
        q=z.melt(id_vars='월',value_vars=fields,var_name='구분',value_name='값').dropna(subset=['값']);q['구분']=q['구분'].map({fields[0]:'매입',fields[1]:'판매'});q['레이블']=q['값'].map(lambda x:fmt(x,unit))
        if q.empty:st.info(f'월별 매입·판매 {unit} 자료가 없습니다.');continue
        base=alt.Chart(q).encode(x=alt.X('월:O',sort=order,scale=alt.Scale(domain=order),axis=alt.Axis(labelAngle=-35),title=None),xOffset=alt.XOffset('구분:N',sort=['매입','판매']),y=alt.Y('값:Q',title=unit,axis=alt.Axis(format=',.0f'),scale=alt.Scale(domain=chart_domain(q['값'],vertical=True))),color=alt.Color('구분:N',scale=alt.Scale(domain=['매입','판매'],range=[PALE,BLUE]),legend=alt.Legend(orient='top'),title=None),tooltip=['월','구분','레이블']);bar=base.mark_bar(cornerRadiusEnd=2);p=base.transform_filter(alt.datum['값']>=0).mark_text(dy=-8,angle=315 if unit=='원' else 0,fontSize=12,fontWeight='bold').encode(text='레이블:N',color=alt.value(INK));n=base.transform_filter(alt.datum['값']<0).mark_text(dy=10,fontSize=11).encode(text='레이블:N',color=alt.value(INK));display_chart((bar+p+n).properties(height=350,title='월별 매입 · 판매'+('수량' if unit=='개' else '금액')))
    q=z.melt(id_vars='월',value_vars=['계산재고','전산재고'],var_name='구분',value_name='값');q['레이블']=q['값'].map(qty)
    if q['값'].notna().any():
        base=alt.Chart(q).encode(x=alt.X('월:O',sort=order,scale=alt.Scale(domain=order),axis=alt.Axis(labelAngle=-35),title=None),y=alt.Y('값:Q',title='개',axis=alt.Axis(format=',.0f'),scale=alt.Scale(domain=chart_domain(q['값'].dropna(),vertical=True))),color=alt.Color('구분:N',scale=alt.Scale(domain=['계산재고','전산재고'],range=[GRAY,TEAL]),legend=alt.Legend(orient='top'),title=None),tooltip=['월','구분','레이블']);line=base.transform_filter(alt.datum['구분']=='계산재고').mark_line(strokeDash=[6,4],point=True);dots=base.transform_filter(alt.datum['구분']=='전산재고').mark_point(filled=True,size=125);labels=base.transform_filter('isValid(datum.값)').mark_text(dy=-12,fontSize=12,fontWeight='bold').encode(text='레이블:N');display_chart((line+dots+labels).properties(height=315,title='월말 재고 추이 · 실제 및 계산'))
    else:st.info('월말 전산재고 또는 수불 계산에 필요한 자료가 없습니다.')
    st.caption('기간 미등록 월은 공란. 계산재고는 가장 가까운 이전 스냅샷과 이후 수불자료로 계산한 잠정치이며 실제 전산재고와 구별합니다.')

def scenario(r,c):
    tiles([('기준일 전산재고',qty(c['재고수량']),date(r['day']),TEAL),('향후 예상 수요',qty(c['예상수요']),f'{r["horizon"]}개월 · 전년/올해 동월 판매',BLUE),('목표재고',qty(c['목표재고']),f'안전재고 {r["safety"]}%',PALE),('재고 적정성(참고)',c['참고평가'],f'목표 대비 {fmt(c["재고비율"],"%")} · 검증 {c["평가"]}',COLORS[c['참고평가']])])
    grouped_bars(pd.DataFrame([{'상품군':c['대분류'],'재고수량':c['재고수량'],'예상수요':c['예상수요'],'목표재고':c['목표재고']}]),'상품군',[('재고수량','현재 재고',TEAL),('예상수요','예상 수요',BLUE),('목표재고','목표 재고',PALE)])
    tiles([('목표 초과',qty(c['참고초과']),f'참고 원가 {won(c["참고초과원가"])}',GOLD),('목표 부족',qty(c['참고부족']),'예상 수요 기반 · 발주량 아님',RED),('예상 판매',qty(c['예상판매']),'추가 매입 없는 시나리오',BLUE),('예상 잔량',qty(c['예상잔량']),f'참고 원가 {won(c["예상잔량원가"])}',TEAL)])
    if c['대분류']=='자판기':st.info('김해롯데만 이동수량 기반 간주매출이며 다른 매장은 ERP 매출입니다. 공통 자판기 품목은 김해 재고와 혼재하므로 재고수불·목표재고 자동 판정은 보류합니다.')
    if c['평가']=='판단 보류':st.warning(f'자동 판정 보류 · 재고 미확인 품목 {int(c["미확인품목"]):,}개 / 재고 이상 품목 {int(c["재고이상품목"]):,}개 / 수요 관측 최소 {int(c["수요관측최소"])}회. 수요 수량 누락·음수 주의: {"있음" if c["수요수치주의"] else "없음"}. 표시된 예상치는 참고 시나리오입니다.')
    st.caption('수요는 공급처를 구분하지 않은 동일 대분류 전체 정상 판매 기준. 과거 동월의 조회기간이 확인된 자료 1~2년 평균. 수량 누락 또는 음수 순수요는 확보 수량 기준(음수는 0) 참고치로만 표시. 품절로 놓친 수요는 미포함. 모든 상품이 대체 가능하다는 상품군 단위 가정이며 모델별 부족·초과가 상쇄될 수 있습니다.')

def render(d,cfg,revision,cache):
    st.caption('PURCHASE REVIEW / 매입 규모 → 판매 결과 → 재고 부담 → 다음 매입 검토')
    dates=[]
    for k in ('purchase','sales'):
        if not d[k].empty:dates.extend([d[k]['거래일'].min(),d[k]['거래일'].max()])
    if not dates:st.info('매입 및 판매 자료를 등록해 주세요.');return
    lo=min(dates).date();hi=max(dates).date();a=max(lo,pd.Timestamp(hi.year,1,1).date())
    c=st.columns([2,1]);dr=c[0].date_input('매입·판매 조회기간',(a,hi),min_value=lo,max_value=hi,key='adequacy_period');exclude=c[1].toggle('사탕 상품 제외',value=True,key='adequacy_candy')
    with st.expander('재고 적정성 기준 설정',expanded=True):
        a1,a2,a3=st.columns(3);horizon=a1.selectbox('향후 수요 고려기간(개월)',[3,6,12],index=2,key='adequacy_horizon');safety=a2.slider('안전재고 비율 (%)',0,30,10,5,key='adequacy_safety');tolerance=a3.slider('적정 범위 ± (%)',0,50,20,5,key='adequacy_tolerance');st.caption('기본값: 향후 12개월 수요 + 안전재고 10%, 목표 ±20% 적정. 검토용 가정이며 회사의 확정 정책은 아닙니다.')
    if len(dr)!=2:return
    with st.spinner('상품군별 매입 실적과 계절별 수요 계산 중…'):r=cache(revision,str(dr[0]),str(dr[1]),horizon,safety,tolerance,exclude,d,cfg)
    c=r['categories'];m=r['models']
    if c.empty:st.info('선택기간에 분석할 자료가 없습니다.');return
    st.caption(f'매입·판매: {date(r["a"])} ~ {date(r["b"])} · 재고: {date(r["day"])} · 판매금액 VAT 포함 · 매입·재고원가 VAT 제외 · 내부 조달 포함, 정상 판매는 내부 반출 제외(본사 외부 판매 포함) · 사탕 제외 설정 시 수량·금액 모두 제외 · 김해롯데 자판기 간주매출 포함 · 타 매장 ERP 유지')
    if r['day']!=r['b']:st.warning(f'조회 종료일과 전산재고 기준일이 다릅니다. 재고 전망은 {date(r["day"])} 이후를 기준으로 계산하며, 조회기간 판매와 재고를 직접 수불 비교하지 않습니다.')
    if not all(r['complete'].values()) or r['missing_qty'] or r['missing_amount'] or r['unknown_sales']:st.warning(f'확보 자료 기준 잠정 분석 · 거래 수량 누락 {r["missing_qty"]:,}행 / 금액 누락 {r["missing_amount"]:,}행 / 대분류 미확정 판매 {r["unknown_sales"]:,}행. 미등록 월 공란.')
    if not r['scope_confirmed'] or not r['timing_confirmed']:st.caption('창고 범위 및 스냅샷 시각 미확정: 원본 전체 창고 기준의 조건부 검토입니다. 확정 재고수불·매입 지시로 사용하지 마세요.')
    st.subheader('01. 매입·판매 실적과 현재 재고');tiles([('매입금액',won(total(c,'매입금액')),f'매입수량 {qty(total(c,"매입수량"))}',BLUE),('판매금액',won(total(c,'판매금액')),f'판매수량 {qty(total(c,"판매수량"))}',BLUE),('전산재고',qty(total(c,'재고수량')),date(r['day']),TEAL),('참고 재고원가',won(total(c,'재고원가')),f'원가 미확정 수량 {qty(total(c,"미평가수량"))}',TEAL)])
    st.subheader('02. 현재 재고는 적정한가요?');status_summary(c);over=c.loc[c['참고평가'].eq('과잉 의심')];under=c.loc[c['참고평가'].eq('부족 의심')];tiles([('과잉 의심 상품군 초과재고(참고)',qty(total(over,'참고초과')),f'원가 확인분 {won(total(over,"참고초과원가"))}',GOLD),('부족 의심 상품군 부족재고(참고)',qty(total(under,'참고부족')),'적정 범위 미달 상품군 기준',RED)]);risk_chart(c)
    st.caption(f"초과·부족 합계는 참고 시나리오입니다. 올해 매입 결정이 잘못되었다는 의미는 아닙니다. 엄격한 데이터 검증 기준 판단 보류 상품군: {c['평가'].eq('판단 보류').sum()}개.")
    st.subheader('03. 상품군별 매입·판매·재고 비교');unit=st.radio('비교 기준',['수량','금액'],horizontal=True,key='adequacy_unit');fields=[('매입수량','매입',PALE),('판매수량','판매',BLUE),('재고수량','전산재고',TEAL)] if unit=='수량' else [('매입금액','매입',PALE),('판매금액','판매',BLUE),('재고원가','재고원가',TEAL)];grouped_bars(c,'대분류',fields,'개' if unit=='수량' else '원',sort=fields[0][0]);st.caption('매입·판매금액은 실적, 재고금액은 기준일의 참고 매입원가입니다. 서로 동일 가치 기준이 아닙니다.')
    st.subheader('04. 전년 대비 동일 품목 매입단가');q=c.loc[c['단가증감률'].notna()].copy();grouped_bars(q,'대분류',[('전년비교단가','전년',PALE),('금년비교단가','금년',BLUE)],'원',sort='금년비교단가');bars(q,'대분류','단가증감률','동일 품목 매입단가 증감률','%');st.caption('동일 품목코드·내부/외부 조달구분 일치분만 비교. 금년 양수 매입수량 가중치 고정, 원가검토 행 제외. 상품 구성 변화에 따른 단가 왜곡 방지. 양년 조회기간 불완전 시 확보된 동일 품목 거래만 비교한 잠정치입니다.')
    st.divider();st.header('05. 상품군 상세 매입 분석');opts=c.sort_values('매입금액',ascending=False,na_position='last')['대분류'].tolist();cat=st.selectbox('상품군 선택',opts,key='adequacy_category');v=c.loc[c['대분류'].eq(cat)].iloc[0];tiles([('매입수량',qty(v['매입수량']),won(v['매입금액']),BLUE),('판매수량',qty(v['판매수량']),won(v['판매금액']),BLUE),('평균 매입단가',won(v['평균매입단가']),'선택기간 매입액 ÷ 매입량',PALE),('전산재고',qty(v['재고수량']),won(v['재고원가']),TEAL)]);st.markdown('**기초에서 기말까지 재고 흐름**');flow(r,v,cat);st.markdown('**향후 수요 및 재고 적정성**');scenario(r,v);st.markdown('**매입 시기와 성수기 판매**');t=r['timing'].loc[r['timing']['대분류'].eq(cat)].iloc[0];tiles([('1~6월 매입 비중',fmt(t['성수기전매입비중'],'%'),'선택기간 양수 매입량 대비 · 확보 자료',PALE),('7~8월 판매 비중',fmt(t['성수기판매비중'],'%'),'선택기간 순판매량 대비 · 확보 자료',BLUE)]);monthly(r['monthly'].loc[r['monthly']['대분류'].eq(cat)])
    st.subheader('06. 우선 검토 상품');st.caption('모델별 수요·재고 기반. 같은 상품군 내 신규 모델로 수요가 대체되는 경우 실제 결과와 차이가 날 수 있습니다. 과잉·부족 의심 모델만 순위에 표시합니다.')
    pool=m.loc[m['모델키'].ne('')];pool=pool.loc[pool['대분류'].eq(cat)] if st.radio('검토 범위',['선택 상품군','전체 상품군'],horizontal=True,key='adequacy_rank_scope')=='선택 상품군' else pool
    over=pool.loc[pool['평가'].eq('과잉 의심')&pool['목표초과'].gt(0)].sort_values('초과원가',ascending=False,na_position='last');under=pool.loc[pool['평가'].eq('부족 의심')&pool['목표부족'].gt(0)].sort_values('목표부족',ascending=False)
    st.markdown('**과잉 의심 TOP 10 · 초과 원가 확인분**');grouped_bars(over.loc[over['초과원가'].notna()],'상품',[('초과원가','초과 원가',GOLD)],'원',top=10);st.caption(f'원가 미확정 과잉 의심 모델 {over["초과원가"].isna().sum():,}개 · 판단 보류 모델 {pool["평가"].eq("판단 보류").sum():,}개')
    st.markdown('**부족 의심 TOP 10 · 부족 수량**');grouped_bars(under,'상품',[('목표부족','부족 수량',RED)],top=10)
    if len(pool):
        opts=pool.sort_values('매입금액',ascending=False,na_position='last').index.tolist();i=st.selectbox('상품 상세 선택',opts,format_func=lambda i:f'{pool.loc[i,"상품"]} · {pool.loc[i,"대분류"]}',key='adequacy_model_'+str(cat if len(pool)!=len(m.loc[m['모델키'].ne('')]) else 'all'));x=pool.loc[i];tiles([('매입수량',qty(x['매입수량']),won(x['매입금액']),BLUE),('판매수량',qty(x['판매수량']),won(x['판매금액']),BLUE),('전산재고',qty(x['재고수량']),won(x['재고원가']),TEAL),('예상 수요',qty(x['예상수요']),'동일 모델 판매이력',PALE),('목표재고',qty(x['목표재고']),x['평가'],COLORS[x['평가']])]);grouped_bars(pd.DataFrame([x]),'상품',[('재고수량','현재 재고',TEAL),('예상수요','예상 수요',BLUE),('목표재고','목표 재고',PALE)])
    st.caption('참고 재고원가: 기준일 이전 양수 매입의 SKU별 가중단가(원가검토 제외). 초과원가·예상잔량원가는 상품군/모델의 평균 재고원가에 수량을 곱한 시나리오입니다. 실제 회계원가 및 발주 권고와 다릅니다.')
