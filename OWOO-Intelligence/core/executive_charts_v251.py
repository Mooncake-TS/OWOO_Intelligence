"""V2.5.1 executive comparisons only; no warehouse flow rendering."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from .executive_flow import monthly_sales_chart_data, period, ok
DARK='#24354B'; MUTED='#64748B'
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
