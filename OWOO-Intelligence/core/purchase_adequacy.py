"""Category-first historical purchase review and conditional seasonal stock scenarios.
No supplier/lot attribution, no live inventory or confirmed lost sales.
"""
import numpy as np
import pandas as pd
from .sales_policy import display_field, vending_codes
from .analytics import coverage
from .flow_insights import display_name
from .supplier_inventory import candy_codes
from .store_performance import EDIBLE_CANDY, EDIBLE_NAMES
from .loader import namekey

KINDS={'purchase':'매입현황','sales':'판매현황','self_use':'자가사용','disposal':'폐기현황','transfer':'창고이동'}
GROUPS=['대분류','모델키']
STATUS=['적정 범위','과잉 의심','부족 의심','판단 보류']

def sumv(x):return x.sum(min_count=1)

def review(d,cfg,a,b,horizon=12,safety=10,tolerance=20,exclude=True):
    a,b=pd.Timestamp(a).normalize(),pd.Timestamp(b).normalize()
    if a>b or not 1<=horizon<=12 or min(safety,tolerance)<0:raise ValueError('분석 조건 오류')
    mf=d['manifest'];blocked=d['blocked'];m=d['master'].copy()
    m=m.loc[~m['품목코드'].duplicated(False)].set_index('품목코드')
    m['대분류']=m['대분류'].fillna('').replace('','미분류')
    vc=vending_codes(d['master']);m.loc[m.index.isin(vc),'대분류']='자판기'
    m['모델키']=m['모델번호'].fillna('').replace('',np.nan).fillna(pd.Series(m.index,index=m.index))
    m['표시명']=[display_name(n,s) for n,s in zip(m['품목명'],m.get('SIZE',pd.Series('',index=m.index)))]
    names=m.groupby(GROUPS)['표시명'].agg(lambda x: x.value_counts().index[0] if len(x) else '')
    excluded=(candy_codes(d['master'])|EDIBLE_CANDY) if exclude else set()
    def meta(x,key):
        x=x.copy()
        if key not in x:x[key]=''
        x['대분류']=x[key].map(m['대분류']).fillna(x.get('대분류',pd.Series('',index=x.index))).replace('','미분류').fillna('미분류')
        x['모델키']=x[key].map(m['모델키']).fillna('')
        if exclude:
            bad=x[key].isin(excluded)|x.get('소분류',pd.Series('',index=x.index)).map(namekey).eq('사탕')|x.get('품목명',pd.Series('',index=x.index)).map(namekey).isin(EDIBLE_NAMES)
            x=x.loc[~bad].copy()
        return x
    frames={k:meta(d[k],'연결품목코드') for k in KINDS}
    for f in frames.values():
        if f.empty:
            for col,typ in [('거래일','datetime64[ns]'),('수량','float64'),('공급가액','float64'),('내부거래','bool')]:
                if col not in f:f[col]=pd.Series(dtype=typ)
    p=frames['purchase'];s=frames['sales'];sf=display_field(s);normal=s.loc[~s['내부거래']] if len(s) else s
    tot=meta(d['stock_totals'],'품목코드');stock=meta(d['stock'],'품목코드')
    for f,field in [(tot,'합계'),(stock,'재고수량')]:
        if f.empty:
            if '기준일' not in f:f['기준일']=pd.Series(dtype='datetime64[ns]')
            if field not in f:f[field]=pd.Series(dtype=float)
    dates=sorted(pd.Timestamp(t) for t in tot.get('기준일',pd.Series(dtype='datetime64[ns]')).dropna().unique()) if 'stock' not in blocked else []
    day=max((t for t in dates if t<=b),default=pd.NaT)
    opening=max((t for t in dates if t<=a),default=pd.NaT)
    def same_scope(start,end):
        # Historical exports may cover different stores as facilities open/close.
        if stock.empty:return False
        x=stock.loc[stock['기준일'].eq(start),'창고명'];y=stock.loc[stock['기준일'].eq(end),'창고명']
        return set(x)==set(y) and bool(len(x) and len(y))
    def cut(x,start,end):return x.loc[x['거래일'].between(start,end)] if len(x) else x
    def cov(k,start,end):return start<=end and k not in blocked and coverage(mf,KINDS[k],start,end)
    def agg(x,key,field):return x.groupby(key)[field].sum(min_count=1) if len(x) else pd.Series(dtype=float)
    def addcol(z,x,key,field,out,ok=False):
        g=agg(x,key,field);z[out]=g.reindex(z.index)
        if ok:z.loc[~z.index.isin(g.index),out]=0.
    pp=cut(p,a,b);ss=cut(normal,a,b);pa,pb=a-pd.DateOffset(years=1),b-pd.DateOffset(years=1)
    prior_p=cut(p,pa,pb);prior_s=cut(normal,pa,pb)
    def at(t):return tot.loc[tot['기준일'].eq(t)].copy() if pd.notna(t) else tot.iloc[:0].copy()
    now=at(day);op=at(opening)
    # Valuation from valid positive receipts through the snapshot, excluding reviewed outliers.
    def valid_prices(x):
        if x.empty:return x
        mask=x['수량'].gt(0)&x['공급가액'].gt(0)&x['연결품목코드'].ne('')
        if '원가검토' in x:mask &= ~x['원가검토'].fillna(True)
        return x.loc[mask].copy()
    ref=valid_prices(p.loc[p['거래일'].le(day)] if len(p) and pd.notna(day) else p.iloc[:0]);g=ref.groupby('연결품목코드')[['수량','공급가액']].sum() if len(ref) else pd.DataFrame(columns=['수량','공급가액']);prices=g['공급가액']/g['수량']
    now['단가']=now['품목코드'].map(prices);now['재고원가']=now['합계']*now['단가'];now.loc[now['합계'].eq(0),'재고원가']=0.
    now['미평가수량']=now['합계'].abs().where(now['단가'].isna(),0)
    # Warehouse/report mismatch and negative positions flag unreliable categories/models.
    snap=stock.loc[stock['기준일'].eq(day)] if pd.notna(day) else stock.iloc[:0]
    by=agg(snap,'품목코드','재고수량');now['재고이상']=now['합계'].isna()|now['합계'].lt(0)|(now['품목코드'].map(by).fillna(0)-now['합계']).abs().gt(1e-6)|now['품목코드'].isin(snap.loc[snap['재고수량'].lt(0),'품목코드'])
    # Only completed calendar months ending on/before the stock date. Up to two observations of each season.
    history=[];future=[];hist=normal.iloc[:0];complete_months=[]
    if pd.notna(day):
        last=day.to_period('M') if day==day.to_period('M').end_time.normalize() else day.to_period('M')-1
        months=pd.period_range(last-23,last,freq='M')
        complete_months=[q for q in months if cov('sales',q.start_time,q.end_time.normalize())]
        hist=cut(normal,months[0].start_time,last.end_time.normalize());hist=hist.assign(월=hist['거래일'].dt.to_period('M')) if len(hist) else hist.assign(월=pd.Series(dtype='period[M]'))
        # Forecast begins the next day; first partial month prorated only if non-month-end snapshot.
        fstart=day+pd.Timedelta(days=1);fend=fstart+pd.DateOffset(months=horizon)-pd.Timedelta(days=1)
        for q in pd.period_range(fstart,fend,freq='M'):
            weight=((min(fend,q.end_time.normalize())-max(fstart,q.start_time)).days+1)/q.days_in_month
            peers=[v for v in complete_months if v.month==q.month];future.append((q,weight,peers))
        history=months.tolist()
    # At least one observed same calendar month per future month; zero demand not a positive forecast.
    def forecast(z,key):
        demand=pd.Series(0.,index=z.index);nobs=[];bad=pd.Series(False,index=z.index)
        h=hist.loc[hist['월'].isin(complete_months)] if len(hist) else hist
        for q,w,peers in future:
            nobs.append(len(peers))
            if not peers:continue
            hq=h.loc[h['월'].isin(peers)]
            v=agg(hq,key,'수량').reindex(z.index).fillna(0)
            bad |= z.index.isin(agg(hq.loc[hq['수량'].isna()],key,'수량').index)|v.lt(0)
            demand+=v.clip(lower=0)*w/len(peers)
        eligible=bool(future and all(nobs))
        z['예상수요']=demand if eligible else np.nan
        z['수요수치주의']=bad
        z['수요자료완전']=eligible&~bad
        z['수요관측최소']=min(nobs,default=0)
    # Matched SKU and procurement channel, weighted by current-period quantity, same items only.
    def price_index(z,key):
        cols=['연결품목코드','내부거래']
        def price_rows(x):
            v=valid_prices(x)
            if v.empty:return pd.DataFrame(columns=cols+['수량','공급가액'])
            return v.groupby(cols,as_index=False)[['수량','공급가액']].sum()
        cur=price_rows(pp);old=price_rows(prior_p);q=cur.merge(old,on=cols,suffixes=('','_전년'))
        q['기준금액']=q['수량']*q['공급가액_전년']/q['수량_전년'];q=meta(q,'연결품목코드')
        for f,out in [('기준금액','전년동일구성금액'),('공급가액','금년동일구성금액'),('수량','비교수량')]:addcol(z,q,key,f,out)
        z['단가증감률']=z['금년동일구성금액']/z['전년동일구성금액'].where(z['전년동일구성금액'].gt(0))-1
        z['전년비교단가']=z['전년동일구성금액']/z['비교수량'].where(z['비교수량'].gt(0));z['금년비교단가']=z['금년동일구성금액']/z['비교수량'].where(z['비교수량'].gt(0))
        z['단가비교기간완전']=cov('purchase',a,b) and cov('purchase',pa,pb)
    # category totals from all selected activity, not just purchased items; model names remain drilldown keys.
    def group_review(key):
        scope=[pp,ss,now,op,prior_p,prior_s];idx=pd.Index([]) if isinstance(key,str) else pd.MultiIndex.from_tuples([],names=key)
        for f in scope:
            if len(f):idx=idx.union(f.groupby(key).size().index)
        z=pd.DataFrame(index=idx);z.index.names=[key] if isinstance(key,str) else key
        for f,field,out,ok in [(pp,'수량','매입수량',cov('purchase',a,b)),(pp,'공급가액','매입금액',cov('purchase',a,b)),(ss,'수량','판매수량',cov('sales',a,b)),(ss,sf,'판매금액',cov('sales',a,b)),(prior_p,'수량','전년매입수량',cov('purchase',pa,pb)),(prior_s,'수량','전년판매수량',cov('sales',pa,pb)),(now,'합계','재고수량',False),(now,'재고원가','재고원가',False),(now,'미평가수량','미평가수량',False),(op,'합계','기초수량',False)]:addcol(z,f,key,field,out,ok)
        z['평균매입단가']=z['매입금액']/z['매입수량'].where(z['매입수량'].gt(0))
        # Missing active SKU rows are not silently zero. Activity after snapshot is not used.
        recent_start=day-pd.DateOffset(months=12)+pd.Timedelta(days=1) if pd.notna(day) else a
        act=pd.concat([cut(p,recent_start,day),cut(normal,recent_start,day)],ignore_index=True) if pd.notna(day) else pp.iloc[:0]
        missing=act.loc[act['연결품목코드'].ne('')&~act['연결품목코드'].isin(now['품목코드'])].drop_duplicates('연결품목코드')
        z['미확인품목']=missing.groupby(key).size().reindex(z.index).fillna(0).astype(int)
        z['재고이상품목']=now.loc[now['재고이상']].groupby(key).size().reindex(z.index).fillna(0).astype(int)
        forecast(z,key);z['목표재고']=np.ceil(z['예상수요']*(1+safety/100));z['재고비율']=z['재고수량']/z['목표재고'].where(z['목표재고'].gt(0))
        cat=z.index if isinstance(key,str) else z.index.get_level_values('대분류')
        scenario=z['재고수량'].ge(0)&z['예상수요'].gt(0)&(cat!='자판기')
        ok=scenario&z['수요자료완전']&z['재고이상품목'].eq(0)&z['미확인품목'].eq(0)
        # Unknown identity or classification cannot support an automated judgement.
        cat=z.index if isinstance(key,str) else z.index.get_level_values('대분류');ok &= cat!='미분류'
        if not isinstance(key,str):ok &= z.index.get_level_values('모델키')!=''
        z['평가']=np.select([~ok,z['재고비율'].gt(1+tolerance/100),z['재고비율'].lt(1-tolerance/100)],['판단 보류','과잉 의심','부족 의심'],default='적정 범위')
        z['참고평가']=np.select([~scenario|(cat=='미분류'),z['재고비율'].gt(1+tolerance/100),z['재고비율'].lt(1-tolerance/100)],['판단 보류','과잉 의심','부족 의심'],default='적정 범위')
        z['참고초과']=(z['재고수량']-z['목표재고']).clip(lower=0).where(scenario)
        z['참고부족']=(z['목표재고']-z['재고수량']).clip(lower=0).where(scenario)
        z['목표초과']=(z['재고수량']-z['목표재고']).clip(lower=0).where(ok);z['목표부족']=(z['목표재고']-z['재고수량']).clip(lower=0).where(ok)
        z['예상잔량']=(z['재고수량']-z['예상수요']).clip(lower=0).where(scenario)
        z['예상판매']=np.minimum(z['재고수량'],z['예상수요']).where(scenario)
        z['참고재고단가']=z['재고원가']/z['재고수량'].where(z['재고수량'].gt(0)&z['미평가수량'].eq(0))
        z['초과원가']=(z['목표초과']*z['참고재고단가']).where(z['목표초과'].ne(0),0);z['참고초과원가']=(z['참고초과']*z['참고재고단가']).where(z['참고초과'].ne(0),0);z['예상잔량원가']=z['예상잔량']*z['참고재고단가'];price_index(z,key)
        z['재고비율']=z['재고비율'].where(scenario)
        # Do not show actual annual sell-through against a mismatched snapshot.
        z['공급대비판매율']=z['판매수량']/(z['기초수량']+z['매입수량']).where((z['기초수량']+z['매입수량']).gt(0)) if opening==a-pd.Timedelta(days=1) and day==b and cov('purchase',a,b) and cov('sales',a,b) else np.nan
        return z.reset_index()
    cats=group_review('대분류');models=group_review(GROUPS)
    models['상품']=pd.Series(pd.MultiIndex.from_frame(models[GROUPS]).map(names),index=models.index).fillna(models['모델키']) if len(models) else pd.Series(dtype=str)
    models['상품']=models['상품'].replace('','모델 미확정');dup=models['상품'].duplicated(False);models.loc[dup,'상품']=models.loc[dup,'상품']+' ('+models.loc[dup,'모델키']+')'
    # Build category/month series with observed and calculated stock. Actual snapshot wins.
    rows=[];allcats=cats['대분류'].tolist()
    for q in pd.period_range(a,b,freq='M'):
        start=max(a,q.start_time);end=min(b,q.end_time.normalize());actual=at(end)
        pr=cut(p,start,end);sa=cut(normal,start,end);pc=cov('purchase',start,end);sc=cov('sales',start,end)
        groups=[(pr,'수량','매입수량',pc),(pr,'공급가액','매입금액',pc),(sa,'수량','판매수량',sc),(sa,sf,'판매금액',sc),(actual,'합계','전산재고',None)]
        zz=pd.DataFrame(index=pd.Index(allcats,name='대분류'))
        for f,field,label,ok in groups:
            addcol(zz,f,'대분류',field,label,bool(ok))
            if ok is False:zz[label]=np.nan
        zz['계산재고']=np.nan
        anchor=max((t for t in dates if t<end),default=pd.NaT)
        if pd.notna(anchor) and all(cov(k,anchor+pd.Timedelta(days=1),end) for k in KINDS) and (end not in dates or same_scope(anchor,end)):
            base=agg(at(anchor),'대분류','합계').reindex(zz.index);delta=pd.Series(0.,index=zz.index);bad=set()
            for k in ('purchase','sales','self_use','disposal'):
                f=cut(frames[k],anchor+pd.Timedelta(days=1),end);g=agg(f,'대분류','수량');bad.update(f.loc[f['수량'].isna(),'대분류']);delta+=g.reindex(zz.index).fillna(0)*(1 if k=='purchase' else -1)
            zz['계산재고']=(base+delta).where(~zz.index.isin(bad|{'자판기'}))
        zz['월']=str(q);rows.extend(zz.reset_index().to_dict('records'))
    monthly=pd.DataFrame(rows,columns=['대분류','월','매입수량','매입금액','판매수량','판매금액','전산재고','계산재고'])
    # Retrospective flow uses a distinct opening-to-closing interval (EOD assumption).
    flows=[]
    if pd.notna(opening) and pd.notna(day) and opening<day:
        start=opening+pd.Timedelta(days=1);ok=all(cov(k,start,day) for k in KINDS) and same_scope(opening,day)
        fs={k:cut(frames[k],start,day) for k in ('purchase','sales','self_use','disposal')};ns=cut(normal,start,day)
        for cat in allcats:
            def v(f,field):
                f=f.loc[f['대분류'].eq(cat)];return sumv(f[field]) if len(f) else 0.
            z0=op.loc[op['대분류'].eq(cat),'합계'];z1=now.loc[now['대분류'].eq(cat),'합계'];initial=sumv(z0);close=sumv(z1)
            vals={k:v(f,'수량') for k,f in fs.items()};sold=v(ns,'수량');other=vals['sales']-sold+vals['self_use']+vals['disposal'];calc=initial+vals['purchase']-sold-other if ok and not any(f.loc[f['대분류'].eq(cat),'수량'].isna().any() for f in fs.values()) else np.nan
            if cat=='자판기':calc=np.nan
            flows.append({'대분류':cat,'기초':initial,'매입':vals['purchase'],'판매':sold,'기타반출':other,'계산재고':calc,'전산재고':close,'수불차이':close-calc,'완전':ok})
    # Seasonal timing uses only selected period; share denominator includes signed transactions, no out-of-period extrapolation.
    timing=[]
    for cat in allcats:
        q=pp.loc[pp['대분류'].eq(cat)];y=ss.loc[ss['대분류'].eq(cat)];q=q.loc[q['수량'].gt(0)];pqty=sumv(q['수량']);sqty=sumv(y['수량']);pre=q.loc[q['거래일'].dt.month.le(6),'수량'].sum();peak=y.loc[y['거래일'].dt.month.isin([7,8]),'수량'].sum()
        timing.append({'대분류':cat,'성수기전매입비중':pre/pqty if pd.notna(pqty) and pqty>0 and 0<=pre<=pqty else np.nan,'성수기판매비중':peak/sqty if pd.notna(sqty) and sqty>0 and 0<=peak<=sqty and not y['수량'].isna().any() else np.nan})
    return {'categories':cats,'models':models,'monthly':monthly,'flow':pd.DataFrame(flows),'timing':pd.DataFrame(timing),'day':day,'opening':opening,'a':a,'b':b,'complete':{k:cov(k,a,b) for k in KINDS},'scope_confirmed':cfg.get('warehouse_scope_confirmed',False),'timing_confirmed':cfg.get('snapshot_timing_confirmed',False),'forecast_months':len(complete_months),'unknown_sales':int(ss['대분류'].eq('미분류').sum()),'missing_qty':sum(int(f['수량'].isna().sum()) for f in (pp,ss)),'missing_amount':int(pp['공급가액'].isna().sum())+int(ss[sf].isna().sum()),'history_unknown':int(hist['대분류'].eq('미분류').sum()),'horizon':horizon,'safety':safety,'tolerance':tolerance}
