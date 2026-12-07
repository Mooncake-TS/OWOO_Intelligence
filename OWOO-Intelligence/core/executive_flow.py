"""Executive product analysis. Raw ERP quantities; reference stock valuation, not FIFO."""
import numpy as np
import pandas as pd
from .analytics import coverage
from .loader import FOLDERS

CODE='연결품목코드'
UNRECORDED=lambda v: '웰리힐리' in str(v) or '소노캄' in str(v)

def period(x,lo,hi):
    return x.loc[x['거래일'].between(lo,hi)] if '거래일' in x else x.iloc[:0]

def total(x,col):
    if x.empty:return 0.0
    if col not in x:return np.nan
    if col in ('ERP금액','참고원가'):return float(x[col].sum(min_count=1))
    if x[col].isna().any():return np.nan
    return float(x[col].sum())

def prices(master,factor=1.1):
    m=master.drop_duplicates('품목코드',keep=False).set_index('품목코드')
    v=pd.to_numeric(m.get('입고단가',pd.Series(index=m.index,dtype=float)),errors='coerce')
    return v.where(v.gt(0))*factor

def valued(x,ref,qty='수량'):
    x=x.copy()
    if x.empty:
        x['참고원가']=pd.Series(dtype=float);return x
    q=x[qty];v=x[CODE].map(ref)
    x['참고원가']=(q*v).where(q.ne(0),0)
    return x

def selected(d,codes,ref):
    out={}
    for k in ('purchase','transfer','adjustment','self_use','disposal','stock','sales'):
        x=d.get('erp_sales',d.get(k,pd.DataFrame())) if k=='sales' else d.get(k,pd.DataFrame())
        x=x.loc[x[CODE].isin(codes)].copy() if CODE in x else x.iloc[:0].copy()
        if k in ('sales','purchase'):
            g=pd.to_numeric(x.get('합계',pd.Series(np.nan,index=x.index)),errors='coerce')
            n=pd.to_numeric(x.get('공급가액',pd.Series(np.nan,index=x.index)),errors='coerce')
            tax=pd.to_numeric(x.get('부가세',pd.Series(np.nan,index=x.index)),errors='coerce')
            x['ERP금액']=g if k=='purchase' else g.where(g.notna(),n+tax)
        out[k]=valued(x,ref,'재고수량' if k=='stock' else '수량')
    adj=out['adjustment'].copy()
    mask=adj['창고명'].map(UNRECORDED)&adj['수량'].lt(0) if not adj.empty else pd.Series(False,index=adj.index,dtype=bool)
    proxy=adj.loc[mask].copy()
    if '수량' in proxy:proxy['수량']=-proxy['수량']
    if '참고원가' in proxy:proxy['참고원가']=-proxy['참고원가']
    out['proxy_sales']=proxy
    out['other_adjustment']=adj.loc[~mask].copy()
    return out

def ok(d,k,lo,hi):return k not in d.get('blocked',set()) and coverage(d['manifest'],FOLDERS[k],lo,hi)

def measure(d,x,k,lo,hi,col='수량'):
    return total(period(x,lo,hi),col) if ok(d,k,lo,hi) else np.nan

def routes(t,hq):
    if t.empty:return t,t,t
    f=t['출고창고명'].eq(hq);to=t['입고창고명'].eq(hq)
    return t[f&~to],t[to&~f],t[~f&~to]

def snapshot(d,x,day):
    # Select the actual global snapshot date, not the last nonzero SKU date.
    s=d.get('stock_totals',pd.DataFrame())
    if s.empty:s=d.get('stock',pd.DataFrame())
    days=s['기준일'] if '기준일' in s else pd.Series(dtype='datetime64[ns]')
    if not days.eq(day).any():return None
    return x.loc[x['기준일'].eq(day)] if '기준일' in x else x.iloc[:0]

def ratio(a,b):return a/b*100 if pd.notna(a) and pd.notna(b) and b>0 else np.nan

def diff_cols(z,metrics):
    for name in metrics:
        a=z['전년 '+name];b=z['금년 '+name];z[name+' 증감']=b-a;z[name+' 증감률(%)']=(b/a.where(a.gt(0))-1)*100
    return z

def yearly(d,x,y,endmonth,hq):
    lo=pd.Timestamp(y,1,1);hi=pd.Timestamp(y,endmonth,1)+pd.offsets.MonthEnd(0)
    start=snapshot(d,x['stock'],lo);end=snapshot(d,x['stock'],hi)
    out,back,other=routes(x['transfer'],hq)
    val=lambda k,c='수량':measure(d,x[k],k,lo,hi,c)
    sn=lambda s,c:total(s,c) if s is not None else np.nan
    a={'기초재고':sn(start,'재고수량'),'기초 참고원가':sn(start,'참고원가'),'매입':val('purchase'),'실제 매입액':val('purchase','ERP금액'),
       '본사→매장':measure(d,out,'transfer',lo,hi),'본사→매장 참고원가':measure(d,out,'transfer',lo,hi,'참고원가'),'매장→본사':measure(d,back,'transfer',lo,hi),'매장간 이동':measure(d,other,'transfer',lo,hi),
       'ERP 판매':val('sales'),'ERP 매출액':val('sales','ERP금액'),'판매 참고원가':val('sales','참고원가'),'조정':val('adjustment'),'자가사용':val('self_use'),'폐기':val('disposal'),
       '기말재고':sn(end,'재고수량'),'기말 참고원가':sn(end,'참고원가')}
    # Report known amounts and explicitly expose incomplete valuations.
    def missing(f,c):return int(f[c].isna().sum()) if f is not None and c in f else (0 if f is not None and f.empty else np.nan)
    a.update({'매입액 누락행':missing(period(x['purchase'],lo,hi),'ERP금액'),'매출액 누락행':missing(period(x['sales'],lo,hi),'ERP금액'),'기초 원가 누락행':missing(start,'참고원가'),'기말 원가 누락행':missing(end,'참고원가'),'공급 원가 누락행':missing(period(out,lo,hi),'참고원가'),'판매 원가 누락행':missing(period(x['sales'],lo,hi),'참고원가')})
    a['조정판매']=measure(d,x['proxy_sales'],'adjustment',lo,hi)
    a['조정(판매제외)']=measure(d,x['other_adjustment'],'adjustment',lo,hi)
    a['판매(조정포함)']=a['ERP 판매']+a['조정판매']
    a['판매율(조정포함)(%)']=ratio(a['판매(조정포함)'],a['기초재고']+a['매입'])
    a['판매가능수량']=a['기초재고']+a['매입'];a['판매가능원가(참고)']=a['기초 참고원가']+a['실제 매입액'];a['ERP 판매율(%)']=ratio(a['ERP 판매'],a['판매가능수량'])
    if end is None:a.update({'본사 기말':np.nan,'매장 기말':np.nan})
    elif end.empty:a.update({'본사 기말':0,'매장 기말':0})
    else:a.update({'본사 기말':total(end[end['창고명'].eq(hq)],'재고수량'),'매장 기말':total(end[~end['창고명'].eq(hq)],'재고수량')})
    return a

def comparison(d,x,year,months,hq,stores=False):
    out,back,other=routes(x['transfer'],hq);s=x['sales'];t=x['transfer'];p=x['purchase'];adj=x['adjustment'];su=x['self_use']
    ws=sorted(set(v for f in x.values() for c in ('창고명','출고창고명','입고창고명') if c in f for v in f[c].dropna().unique() if v))
    rows=[]; bounds=[(mo,mo) for mo in range(months[0],months[1]+1)]
    # Coverage does not depend on warehouse; compute once per period.
    completeness={}
    for y in (year-1,year):
        for mo,_ in bounds:
            lo=pd.Timestamp(y,mo,1);hi=lo+pd.offsets.MonthEnd(0)
            for k in ('purchase','transfer','sales','adjustment'):
                completeness[(y,mo,k)]=ok(d,k,lo,hi)
    for ma,mb in bounds:
        for w in (ws if stores else [None]):
            r={'월':ma}
            if w is not None:r['매장']=w
            for y,prefix in [(year-1,'전년 '),(year,'금년 ')]:
                lo=pd.Timestamp(y,ma,1);hi=pd.Timestamp(y,mb,1)+pd.offsets.MonthEnd(0)
                def filt(f,c):return f[f[c].eq(w)] if w is not None and c in f else f
                sx=filt(s,'창고명');txin=filt(t,'입고창고명');txout=filt(t,'출고창고명')
                xx={'매입':(p,'purchase','수량'),'매입액':(p,'purchase','ERP금액')} if w is None else {}
                xx.update({'본사공급':(filt(out,'입고창고명'),'transfer','수량'),'공급 참고원가':(filt(out,'입고창고명'),'transfer','참고원가'),'ERP 판매':(sx,'sales','수량'),'ERP 매출액':(sx,'sales','ERP금액'),'재고조정':(filt(adj,'창고명'),'adjustment','수량'),'조정판매':(filt(x['proxy_sales'],'창고명'),'adjustment','수량'),'기타 재고조정':(filt(x['other_adjustment'],'창고명'),'adjustment','수량')})
                if w is not None:xx.update({'전체 이동입고':(txin,'transfer','수량'),'전체 이동출고':(txout,'transfer','수량')})
                else:xx.update({'이동 경로합계':(t,'transfer','수량'),'매장간 이동':(other,'transfer','수량')})
                for label,(f,k,c) in xx.items():
                    unknown=w is not None and UNRECORDED(w) and k=='sales'
                    obs=period(f,lo,hi)
                    r[prefix+label]=np.nan if unknown or not completeness[(y,ma,k)] else total(obs,c)
                    if c in ('ERP금액','참고원가'):
                        r[prefix+label+' 누락행']=np.nan if unknown or not completeness[(y,ma,k)] else int(obs[c].isna().sum()) if c in obs else 0
                    if w is None and k in ('purchase','sales','transfer'):
                        r[prefix+label+' 관측합계']=total(obs,c) if not obs.empty else np.nan
                        r[prefix+k+' 조회상태']='조회확인' if completeness[(y,ma,k)] else '조회불완전' 
                special=w is not None and UNRECORDED(w)
                est=r[prefix+'조정판매']
                if special:
                    # No count event in a month is unknown actual sales, not zero sales.
                    event=period(filt(adj,'창고명'),lo,hi)
                    r[prefix+'판매(조정포함)']=est if not event.empty else np.nan
                else:r[prefix+'판매(조정포함)']=r[prefix+'ERP 판매']+(0 if w is not None else est)
            if w is not None:r['판매 상태']='조정일 기준 추정 · 실제 판매월 미상' if UNRECORDED(w) else '전년 기록 없음/비교불가' if not (r['전년 ERP 판매']>0) else 'ERP 조회 기준'
            rows.append(r)
    z=pd.DataFrame(rows)
    return diff_cols(z,[c[3:] for c in z if c.startswith('전년 ') and not c.endswith(('조회상태','누락행','관측합계'))]) if not z.empty else z

def rankings(d,x,master,y,months,hq,store=None):
    lo=pd.Timestamp(y,months[0],1);hi=pd.Timestamp(y,months[1],1)+pd.offsets.MonthEnd(0);priorlo=lo-pd.DateOffset(years=1);priorhi=pd.Timestamp(y-1,months[1],1)+pd.offsets.MonthEnd(0)
    m=master.drop_duplicates('품목코드',keep=False).set_index('품목코드')[['품목명','모델번호','소분류']].copy()
    out,back,_=routes(x['transfer'],hq)
    if store is not None:
        out=out[out['입고창고명'].eq(store)] if not out.empty else out
    s=x['sales'];s=s[s['창고명'].eq(store)] if store is not None and not s.empty else s
    for label,f,k,col,a,b in [('매입',x['purchase'],'purchase','수량',lo,hi),('매입액',x['purchase'],'purchase','ERP금액',lo,hi),('본사공급',out,'transfer','수량',lo,hi),('전년 판매',s,'sales','수량',priorlo,priorhi),('금년 판매',s,'sales','수량',lo,hi),('금년 매출액',s,'sales','ERP금액',lo,hi)]:
        if (store is not None and (k=='purchase' or (k=='sales' and UNRECORDED(store)))) or not ok(d,k,a,b):m[label]=np.nan;continue
        f=period(f,a,b);v=f.groupby(CODE)[col].agg(lambda s:s.sum(min_count=1) if col=='ERP금액' else s.sum() if s.notna().all() else np.nan) if not f.empty else pd.Series(dtype=float)
        m[label]=v.reindex(m.index,fill_value=0)
        if col=='ERP금액':m[label+' 누락행']=(f.groupby(CODE)[col].apply(lambda s:s.isna().sum()) if not f.empty else pd.Series(dtype=float)).reindex(m.index,fill_value=0)
    for label,a,b in [('전년',priorlo,priorhi),('금년',lo,hi)]:
        f=x['proxy_sales'];f=f[f['창고명'].eq(store)] if store is not None and not f.empty else f
        raw=x['adjustment'];raw=raw[raw['창고명'].eq(store)] if store is not None and not raw.empty else raw
        observed=ok(d,'adjustment',a,b)
        z=period(f,a,b)
        v=z.groupby(CODE)['수량'].sum() if not z.empty else pd.Series(dtype=float)
        m[label+' 조정판매']=v.reindex(m.index,fill_value=0) if observed else np.nan
        if store is not None and UNRECORDED(store):
            m[label+' 판매(조정포함)']=m[label+' 조정판매'] if observed and not period(raw,a,b).empty else np.nan
        else:m[label+' 판매(조정포함)']=m[label+' 판매']+(0 if store is not None else m[label+' 조정판매'])
    end=snapshot(d,x['stock'],hi)
    if end is not None and store is not None and not end.empty:end=end[end['창고명'].eq(store)]
    for label,c in [('기말재고','재고수량'),('기말 참고원가','참고원가')]:
        if end is None:m[label]=np.nan
        else:m[label]=(end.groupby(CODE)[c].agg(lambda s:s.sum(min_count=1) if c=='참고원가' else s.sum() if s.notna().all() else np.nan) if not end.empty else pd.Series(dtype=float)).reindex(m.index,fill_value=0)
    if end is not None:m['기말 원가 누락행']=(end.groupby(CODE)['참고원가'].apply(lambda s:s.isna().sum()) if not end.empty else pd.Series(dtype=float)).reindex(m.index,fill_value=0)
    m['판매 증감']=m['금년 판매']-m['전년 판매'];m['판매 증감률(%)']=(m['금년 판매']/m['전년 판매'].where(m['전년 판매'].gt(0))-1)*100
    return m.reset_index()
