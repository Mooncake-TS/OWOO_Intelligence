"""Executive view V2.4: two charts, no additional default tables."""
from html import escape
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from .executive_flow import warehouse_flow, monthly_sales_chart_data, UNRECORDED

BLUE='#3978CF'; DARK='#24354B'; MUTED='#64748B'; LIGHT='#F0F4F9'; BORDER='#CBD5E1'; GREEN='#0F766E'; PALE='#ECFDF5'; ORANGE='#D69B48'

def qty(v):return '—' if pd.isna(v) else f'{v:,.0f}개'
def signed(v):return '—' if pd.isna(v) else f'{v:+,.0f}' if v else '0'

def warehouse_figure(z,meta,hq,year,endmonth,summary):
    # Actual movements are many-to-many and can be negative. A lane-based flow avoids
    # misleading Sankey mass conservation and shows existing shop stock alongside supply.
    n=len(z);height=max(480,240+n*76);fig=go.Figure()
    fig.update_layout(template='plotly_white',height=height,margin=dict(l=5,r=5,t=5,b=6),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(color=DARK),showlegend=False)
    fig.update_xaxes(visible=False,range=[0,100]);fig.update_yaxes(visible=False,range=[0,height]);
    def box(x,y,w,h,text,fill=LIGHT,fg=DARK,size=13):
        fig.add_shape(type='rect',x0=x,x1=x+w,y0=y-h,y1=y,fillcolor=fill,line=dict(color=BORDER,width=1))
        fig.add_annotation(x=x+w/2,y=y-h/2,text=text,showarrow=False,align='center',font=dict(color=fg,size=size))
    def line(x,y,x2,y2,color='#94A3B8',width=1.2):
        fig.add_shape(type='line',x0=x,y0=y,x1=x2,y1=y2,line=dict(color=color,width=width))
    def arrow(x,y,x2,y2):
        fig.add_annotation(x=x2,y=y2,ax=x,ay=y,axref='x',ayref='y',xref='x',yref='y',showarrow=True,arrowhead=2,arrowsize=.85,arrowcolor='#94A3B8',text='')
    def group_sum(col,is_hq):
        if not meta['opening_available']:return np.nan
        s=z.loc[z['창고'].eq(hq) if is_hq else ~z['창고'].eq(hq),col]
        return s.sum(min_count=1) if len(s) else 0.
    top=height-6
    box(1,top,30,58,'본사 연초재고<br><b>'+qty(group_sum('기초재고',True))+'</b>')
    box(35,top,30,58,'매장·기타 연초재고<br><b>'+qty(group_sum('기초재고',False))+'</b>')
    box(69,top,30,58,'기간 내 매입<br><b>'+qty(summary['매입'])+'</b>')
    for xx in (16,50,84):line(xx,top-58,xx,top-70)
    line(16,top-70,84,top-70);arrow(50,top-70,50,top-85)
    box(28,top-85,44,53,'전사 판매가능상품<br><b>'+qty(summary['판매가능수량'])+'</b>',BLUE,'#FFFFFF',15)
    arrow(50,top-138,50,top-151)
    # Header plus warehouse rows. The direct-supply column is actual signed HQ→shop records.
    headings=[(1,24,'창고 / 연초재고'),(29,18,'매입 / 본사 공급'),(51,16,'기타 이동'),(71,13,'판매수량'),(88,11,'기말재고')]
    for xx,ww,label in headings:fig.add_annotation(x=xx+ww/2,y=top-166,text='<b>'+label+'</b>',showarrow=False,font=dict(size=11,color=MUTED))
    for i,r in enumerate(z.to_dict('records')):
        y=top-185-i*76;mid=y-32;hqrow=r['창고']==hq;special=UNRECORDED(r['창고']);name=escape(str(r['창고']))
        box(1,y,24,64,f'<b>{name}</b><br>{qty(r["기초재고"])}', '#E4EDF9' if hqrow else LIGHT,size=12)
        if hqrow:
            supply='당기 매입<br><b>'+qty(r['매입'])+'</b>'
        else:
            supply='본사→창고<br><b>'+qty(r['본사공급'])+'</b>'
            if pd.notna(r['매입']) and r['매입']!=0:supply+='<br>직접 매입 '+qty(r['매입'])
        box(29,y,18,64,supply, '#E4EDF9',size=11)
        other_in=r['이동입고'] if hqrow else r['이동입고']-r['본사공급']
        box(51,y,16,64,('전체 ' if hqrow else '')+'입고 '+qty(other_in)+'<br>출고 '+qty(r['이동출고']),size=11)
        detail=''
        if special:detail='<br>조정 '+qty(r['조정판매'])
        elif pd.notna(r['조정판매']) and r['조정판매']!=0:detail='<br>조정 '+qty(r['조정판매'])
        box(71,y,13,64,'<b>'+qty(r['판매'])+'</b>'+detail,PALE,GREEN,12)
        adjline='<br>조정 '+signed(r['기타 재고조정']) if pd.notna(r['기타 재고조정']) and r['기타 재고조정']!=0 else ''
        box(88,y,11,64,'<b>'+qty(r['기말재고'])+'</b>'+adjline,size=11)
        for xx,xx2 in ((25,29),(47,51),(67,71),(84,88)):arrow(xx,mid,xx2,mid)
    return fig


def monthly_figure(z,year):
    fig=go.Figure();months=[f'{m}월' for m in z['월']]
    def bar(prefix,label,colour):
        k=prefix+' ERP';valid=z[k+' 완전'];vals=z[k];rates=z['ERP 증감률(%)'];delta=z['ERP 증감']
        status=['조회확인' if q else '조회불완전 · 관측분' if pd.notna(v) else '자료 없음' for q,v in zip(valid,vals)]
        extra=[f'{d:+,.0f}개 ({r:+.1f}%)' if pd.notna(r) else f'{d:+,.0f}개 (증감률 산출 불가)' if pd.notna(d) else '비교 불가' for d,r in zip(delta,rates)]
        fig.add_trace(go.Bar(name=label,x=months,y=vals,marker=dict(color=colour,pattern=dict(shape=['' if q else '/' for q in valid])),text=[(f'{v:,.0f}'+(f'<br>{r:+.1f}%' if prefix=='금년' and pd.notna(r) else '')) if pd.notna(v) and v!=0 else '' for v,r in zip(vals,rates)],textfont=dict(size=10),textposition='outside',cliponaxis=False,customdata=list(zip(status,extra)),hovertemplate='%{x}<br>'+label+': %{y:,.0f}개<br>%{customdata[0]}<br>ERP 전년 대비: %{customdata[1]}<extra></extra>'))
    bar('전년',f'{year-1} ERP 판매','#B5CAE3');bar('금년',f'{year} ERP 판매',BLUE)
    for prefix,y,color in [('전년',year-1,'#E5C99B'),('금년',year,ORANGE)]:
        k=prefix+' 조정판매';v=z[k];valid=z[k+' 완전']
        if v.fillna(0).ne(0).any():
            fig.add_trace(go.Bar(name=f'{y} 조정판매 (조정월)',x=months,y=v,marker=dict(color=color,pattern=dict(shape=['' if q else '/' for q in valid])),text=[f'{a:,.0f}' if pd.notna(a) and a!=0 else '' for a in v],textposition='outside',cliponaxis=False,hovertemplate='%{x}<br>조정판매 %{y:,.0f}개<br>실제 판매월 미상<extra></extra>'))
    allv=[float(v) for tr in fig.data for v in tr.y if pd.notna(v)];mx=max([0]+allv);mn=min([0]+allv);pad=max(1,(mx-mn)*.20)
    fig.update_layout(template='plotly_white',barmode='group',height=410,margin=dict(l=5,r=10,t=22,b=20),font=dict(color=DARK,size=12),legend=dict(orientation='h',x=0,y=1.13),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',bargap=.23)
    fig.update_xaxes(categoryorder='array',categoryarray=months,showgrid=False,title=None)
    fig.update_yaxes(range=[mn-pad*.12 if mn<0 else 0,mx+pad],tickformat=',.0f',gridcolor='#E5EAF0',title='판매수량 (개)',zeroline=True)
    return fig


def render_warehouse_and_monthly(st,d,x,year,endmonth,hq,summary):
    st.subheader('창고별 상품 배분 · 판매 흐름')
    st.caption(f'{year}년 1~{endmonth}월 누적 · 연초재고 → 매입·창고이동 → 판매 → 기말 전산재고')
    z,meta=warehouse_flow(d,x,year,endmonth,hq)
    st.plotly_chart(warehouse_figure(z,meta,hq,year,endmonth,summary),width='stretch',theme=None,key='exec_warehouse_flow_v24')
    st.caption('본사 공급은 본사→창고 ERP 이동 순량입니다. 기타 이동은 매장 기준 본사 공급을 제외한 입고 및 전체 출고이며, 본사 행은 전체 입·출고입니다. 음수는 ERP 기록 부호를 유지합니다. 기말재고 아래 조정은 판매로 재분류하지 않은 조정입니다. 자가사용·폐기·기준일 차이 등으로 단순 수불 합계와 다를 수 있습니다.')
    st.caption('인스파이어 스플래쉬베이/스플래시베이는 동일 창고명으로 통합합니다.')
    if meta['purchase_assumed_hq']:st.caption('매입 원본에 창고 정보가 없거나 비어 있는 경우 본사 일괄 입고 기준으로 표시합니다.')
    missing=[label for k,label in [('purchase','매입'),('transfer','창고이동'),('sales','ERP 판매'),('adjustment','재고조정')] if not meta['complete'][k]]
    if missing:st.caption('일부 자료 조회 불완전: '+', '.join(missing)+' · 확인된 기록만 표시. —는 미확인입니다.')
    if not meta['opening_available'] or not meta['closing_available']:st.caption('해당 기준일 재고 스냅샷이 없으면 —로 표시합니다.')
    st.caption('웰리힐리·소노캄의 조정판매는 확인된 감소 조정만 포함하며 실제 판매시점은 알 수 없습니다. 조정 0은 실제 미판매를 의미하지 않습니다.')
    st.subheader('월별 전년 대비 판매수량')
    st.caption(f'{year-1}년 vs {year}년 · 1~{endmonth}월 동기간 비교')
    v=monthly_sales_chart_data(d,x,year,endmonth)
    st.plotly_chart(monthly_figure(v,year),width='stretch',theme=None,key='exec_monthly_yoy_v24')
    st.caption('ERP 판매끼리 전년 비교합니다. 조정판매는 실제 판매월이 아닌 조정월에 별도 표시하며 증감률 계산에서 제외합니다. 금년 ERP 막대에는 전년 대비 증감률도 표시하며, 마우스를 올리면 증감수량을 확인할 수 있습니다. 빗금은 조회불완전 관측분, 막대 없음은 0 또는 자료 미등록(상태는 아래 안내)입니다.')
    notes=[]
    for prefix,y in [('전년',year-1),('금년',year)]:
        missing=v.loc[v[prefix+' ERP'].isna(),'월'].tolist();partial=v.loc[v[prefix+' ERP'].notna() & ~v[prefix+' ERP 완전'],'월'].tolist();adjmiss=v.loc[~v[prefix+' 조정판매 완전'],'월'].tolist()
        if missing:notes.append(f'{y} ERP 미등록: '+', '.join(map(str,missing))+'월')
        if partial:notes.append(f'{y} ERP 조회불완전: '+', '.join(map(str,partial))+'월')
        if adjmiss:notes.append(f'{y} 조정자료 조회불완전: '+', '.join(map(str,adjmiss))+'월')
    if notes:st.caption(' · '.join(notes))

# V2.5: executive comparison charts. Keep V2.4 helpers for backward compatibility.
from .executive_flow import period, ok

THEME_BLUE='#2563EB'; THEME_GREY='#CBD5E1'; RED='#B91C1C'; POS='#0F766E'

def store_sales_amounts(d,x,year,months):
    """Observed VAT-inclusive ERP revenue, never value adjustment sales at an invented price."""
    records=[]; states={}
    for y,p in ((year-1,'전년'),(year,'금년')):
        lo=pd.Timestamp(y,months[0],1);hi=pd.Timestamp(y,months[1],1)+pd.offsets.MonthEnd(0)
        f=period(x['sales'],lo,hi)
        states[p]=ok(d,'sales',lo,hi)
        if 'sales' in d.get('blocked',set()):f=f.iloc[:0]
        if not f.empty and {'창고명','ERP금액'}.issubset(f):
            f=f.copy();f['창고명']=f['창고명'].fillna('').replace('', '창고 미기재')
            g=f.groupby('창고명')['ERP금액'].sum(min_count=1)
        else:g=pd.Series(dtype=float)
        records.append(g.rename(p))
    z=pd.concat(records,axis=1)
    for p,g in zip(('전년','금년'),records):
        if states[p]:z.loc[~z.index.isin(g.index),p]=0.
    z=z.loc[z[['전년','금년']].fillna(0).ne(0).any(axis=1)].copy()
    # Missing amounts (all-null observed rows) are not silently replaced by zero.
    z['증감']=z['금년']-z['전년'] if all(states.values()) else np.nan
    return z.sort_values(['금년','전년'],ascending=False,na_position='last').reset_index(names='항목'),states


def combined_monthly_sales(d,x,year,months):
    z=monthly_sales_chart_data(d,x,year,months[1]);z=z[z['월'].ge(months[0])].copy()
    for p in ('전년','금년'):
        # Sum observed counts. No adjustment file is not proof of zero sales.
        z[p]=z[[p+' ERP',p+' 조정판매']].sum(axis=1,min_count=1)
    valid=z['전년 ERP 완전'] & z['금년 ERP 완전'] & z['전년'].notna() & z['금년'].notna()
    z['증감']=(z['금년']-z['전년']).where(valid)
    z['항목']=z['월'].astype(str)+'월'
    return z


def comparison_bars(z,year,money=False):
    """THEME-style grouped horizontal bars and a dedicated right-side delta column."""
    fig=go.Figure(); labels=z['항목'].astype(str).tolist(); unit='원' if money else '개'
    for p,c,y in [('금년',THEME_BLUE,year),('전년',THEME_GREY,year-1)]:
        v=z[p];fig.add_trace(go.Bar(y=labels,x=v,orientation='h',name=str(y),marker_color=c,
            text=[f'{a:,.0f}{unit}' if pd.notna(a) and a!=0 else '' for a in v],textposition='outside',cliponaxis=False,
            textfont=dict(size=12,color=MUTED),hovertemplate='%{y}<br>'+str(y)+': %{x:,.0f}'+unit+'<extra></extra>'))
    a=pd.concat([z['전년'],z['금년']]).dropna(); mx=max(1,float(a.max())) if len(a) else 1;mn=min(0,float(a.min())) if len(a) else 0;span=mx-mn
    fig.update_layout(template='plotly_white',barmode='group',height=max(350,94+len(labels)*54),
        margin=dict(l=8,r=8,t=48,b=20),font=dict(color=DARK,size=13),legend=dict(orientation='h',x=0,y=1.06,yanchor='bottom'),
        paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',bargap=.25,bargroupgap=.04)
    fig.update_yaxes(autorange='reversed',categoryorder='array',categoryarray=labels,automargin=True,showgrid=False,tickfont=dict(color=MUTED))
    fig.update_xaxes(domain=[0,.76],range=[mn-span*.12 if mn<0 else 0,mx+span*.31],showgrid=False,showticklabels=False,zeroline=mn<0,title=None)
    fig.add_annotation(x=.99,y=1.025,xref='paper',yref='paper',text='<b>전년 대비 증감</b>',xanchor='right',showarrow=False,font=dict(size=12,color=MUTED))
    for label,delta in zip(labels,z['증감']):
        color=MUTED if pd.isna(delta) or delta==0 else POS if delta>0 else RED
        text='—' if pd.isna(delta) else ('0'+unit if delta==0 else f'{delta:+,.0f}{unit}')
        fig.add_annotation(x=.99,y=label,xref='paper',yref='y',xanchor='right',showarrow=False,text='<b>'+text+'</b>',font=dict(size=12,color=color))
    return fig


def render_sales_comparisons(st,d,x,year,months):
    a,b=months
    st.subheader('매장별 판매금액 · 전년 대비')
    st.caption(f'{year-1}년 / {year}년 {a}~{b}월 · ERP 매출액(VAT 포함)')
    z,states=store_sales_amounts(d,x,year,months)
    if z.empty:st.info('해당 기간 판매금액 자료 없음')
    else:st.plotly_chart(comparison_bars(z,year,True),width='stretch',theme=None,key='exec_store_amount_v25',config={'displayModeBar':False})
    st.caption('웰리힐리·소노캄의 조정판매는 정산금액 자료가 없어 매출액에 임의 환산하지 않습니다.'+(' · 조회 불완전으로 증감 산출 제외' if not all(states.values()) else ''))
    st.subheader('월별 판매수량 · 전년 대비')
    v=combined_monthly_sales(d,x,year,months)
    st.plotly_chart(comparison_bars(v,year),width='stretch',theme=None,key='exec_month_qty_v25',config={'displayModeBar':False})
    st.caption('판매수량은 ERP 판매와 웰리힐리·소노캄 감소조정을 합산합니다. 조정판매는 조정월에 반영하며 실제 판매월은 다를 수 있습니다.'+(' 전년 조정자료가 없거나 조회가 불완전한 월이 있어 증감은 확인된 수량 기준입니다.' if not (v['전년 조정판매 완전'] & v['금년 조정판매 완전']).all() else ''))
