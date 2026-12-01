"""Time-respecting monthly sales forecasts; external sales only, VAT excluded."""
import numpy as np
import pandas as pd
from core.analytics import coverage
from .lstm import LSTM
MODELS=['전년 동월','계절성+최근 성장','LSTM']

def daily_sales(sales,manifest,blocked=False,allow_partial=True):
    if blocked or sales.empty:return pd.Series(dtype=float,name='매출')
    s=sales.loc[~sales['내부거래']].copy()
    dates=pd.to_datetime(s['거래일']).dt.normalize(); s['거래일']=dates
    spans=manifest.loc[manifest['자료'].eq('판매현황') & manifest['상태'].eq('읽음'),['조회시작','조회종료']].apply(pd.to_datetime,errors='coerce').dropna()
    if spans.empty:return pd.Series(dtype=float,name='매출')
    idx=pd.date_range(spans['조회시작'].min(),spans['조회종료'].max());covered=np.zeros(len(idx),bool)
    for a,b in spans.itertuples(index=False,name=None):covered|=(idx>=a)&(idx<=b)
    grouped=s.groupby('거래일')['공급가액'];z=grouped.sum(min_count=1).reindex(idx)
    # Observed-only mode sums known amounts; days with no known amounts remain unknown.
    # Strict mode additionally excludes any day containing missing amounts.
    bad=grouped.count().ne(grouped.size()); bad_dates=bad.index[bad]
    z.loc[covered & ~idx.isin(grouped.size().index)]=0.;z.loc[~covered]=np.nan
    if not allow_partial:z.loc[z.index.isin(bad_dates)]=np.nan
    return z.astype(float).rename('매출')

def full_months(daily):
    out={}
    if daily.empty:return pd.Series(dtype=float)
    for m in pd.period_range(daily.index.min(),daily.index.max(),freq='M'):
        x=daily.reindex(pd.date_range(m.start_time,m.end_time.normalize()))
        out[m]=float(x.sum()) if x.notna().all() else np.nan
    return pd.Series(out,dtype=float)

def trend_factor(monthly,cutoff):
    pairs=[]
    for m in sorted(monthly.index,reverse=True):
        if m.end_time.normalize()>cutoff:continue
        a=monthly.get(m,np.nan);b=monthly.get(m-12,np.nan)
        if pd.notna(a) and pd.notna(b) and a>=0 and b>0:pairs.append((a,b))
        if len(pairs)==3:break
    return float(np.clip(sum(a for a,b in pairs)/sum(b for a,b in pairs),.5,2.)) if len(pairs)>=2 else 1.

def seasonal_base(monthly,m):
    for years in range(1,6):
        p=m-12*years;v=monthly.get(p,np.nan)
        if pd.notna(v):return max(0.,float(v)),str(p)
    return np.nan,''

def _features(daily,t,scale,steps=14):
    prior=t-pd.DateOffset(years=1);idx=pd.date_range(prior-pd.Timedelta(days=steps-1),prior)
    a=daily.reindex(idx).to_numpy(float)
    if not np.isfinite(a).all():return None
    # calendar of the corresponding target sequence, not future observations
    c=pd.date_range(t-pd.Timedelta(days=steps-1),t);angle=2*np.pi*c.dayofyear.to_numpy()/365.25
    weekday=c.dayofweek.to_numpy();one=np.eye(7)[weekday]
    return np.column_stack([np.clip(a/scale,-5,15),np.sin(angle),np.cos(angle),one])

def train(daily):
    if daily.empty:return None,0
    scale=max(float(daily.abs().mean()),1.) if daily.notna().any() else 1.
    xs=[];ys=[]
    for t,value in daily.dropna().items():
        x=_features(daily,t,scale)
        if x is not None:xs.append(x);ys.append(value/scale)
    if len(xs)<60:return None,len(xs)
    x=np.asarray(xs);y=np.asarray(ys);model=LSTM(x.shape[2]).fit(x,y)
    return (model,scale,max(0.,float(daily.max()))*2),len(xs)

def predict_month(daily,m,model):
    if model is None:return np.nan
    net,scale,cap=model;xs=[]
    for t in pd.date_range(m.start_time,m.end_time.normalize()):
        x=_features(daily,t,scale)
        if x is None:return np.nan
        xs.append(x)
    return float(np.clip(net.predict(np.asarray(xs))*scale,0,cap).sum())

def forecasts(daily,months):
    hist=full_months(daily);cut=daily.index.max() if not daily.empty else pd.Timestamp('1900-01-01');factor=trend_factor(hist,cut)
    model,n=train(daily);rows=[]
    for m in months:
        b,source=seasonal_base(hist,m);rows.append({'월':str(m),'참조월':source,MODELS[0]:b,MODELS[1]:b*factor,MODELS[2]:predict_month(daily,m,model)})
    return pd.DataFrame(rows),n,factor

def backtest(daily):
    hist=full_months(daily);rows=[]
    # Rolling-origin, up to 6 latest complete months having a prior-year reference.
    eligible=[m for m,v in hist.items() if pd.notna(v) and pd.notna(hist.get(m-12,np.nan))]
    for m in eligible[-6:]:
        tr=daily.loc[daily.index<m.start_time];z,n,_=forecasts(tr,[m]);r=z.iloc[0].to_dict();r['실제']=hist[m];r['학습표본']=n;rows.append(r)
    return pd.DataFrame(rows,columns=['월','참조월']+MODELS+['실제','학습표본'])

def choose_model(bt):
    if bt.empty:return MODELS[0],pd.DataFrame(columns=['모형','검증월','WAPE(%)','편향(%)'])
    # Compare identical validation months; if LSTM has too little overlap, compare only baselines.
    models=MODELS if bt[MODELS+['실제']].dropna().shape[0]>=3 else MODELS[:2]
    z=bt.dropna(subset=models+['실제']);den=z['실제'].abs().sum();rows=[]
    for m in models:
        rows.append({'모형':m,'검증월':len(z),'WAPE(%)':100*(z[m]-z['실제']).abs().sum()/den if den>0 else np.nan,'편향(%)':100*(z[m]-z['실제']).sum()/den if den>0 else np.nan})
    scores=pd.DataFrame(rows);valid=scores.loc[scores['WAPE(%)'].notna() & scores['검증월'].ge(3)]
    return (valid.sort_values('WAPE(%)',kind='stable').iloc[0]['모형'] if not valid.empty else MODELS[0]),scores

def business_plan(daily,year,asof=None):
    if daily.empty:return pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),{},pd.Series(dtype=float)
    hist=full_months(daily);cut=pd.Timestamp(asof) if asof is not None else daily.index.max();cut=min(cut,daily.index.max(),pd.Timestamp(year,12,31))
    # use only completed months as of cut; freeze training at the latest fully observed month end
    hist=hist.loc[[m.end_time.normalize()<=cut for m in hist.index]];known=hist.dropna()
    if known.empty:return pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),{},hist
    last=known.index[-1].end_time.normalize();tr=daily.loc[:last];bt=backtest(tr);selected,scores=choose_model(bt)
    months=pd.period_range(f'{year}-01',f'{year}-12',freq='M');future=[m for m in months if m.start_time>last];pred,n,factor=forecasts(tr,future)
    lookup=pred.set_index('월') if not pred.empty else pd.DataFrame();rows=[]
    for m in months:
        actual=hist.get(m,np.nan);base={'월':str(m),'실적':actual,'기준전망':np.nan,'적용모형':'실적' if pd.notna(actual) else '자료 없음','참조월':'',**{k:np.nan for k in MODELS}}
        if pd.notna(actual):base['기준전망']=actual
        elif m.start_time>last and not lookup.empty:
            r=lookup.loc[str(m)];base.update({k:r[k] for k in MODELS});base['참조월']=r['참조월'];use=selected if pd.notna(r[selected]) else MODELS[1] if pd.notna(r[MODELS[1]]) else MODELS[0]
            if pd.notna(r[use]):base.update(기준전망=r[use],적용모형=use if use==selected else use+' (대체)')
        rows.append(base)
    return pd.DataFrame(rows),bt,scores,{'선택모형':selected,'LSTM 학습표본':n,'학습기준일':str(last.date()),'최근성장배수':factor},hist

def scenario(plan,visitor=0.,spend=0.,gdp_delta=0.,cpi_delta=0.,gdp_beta=0.,cpi_beta=0.,spread=5.):
    z=plan.copy();factor=max(0.,1+visitor/100)*max(0.,1+(spend+gdp_delta*gdp_beta+cpi_delta*cpi_beta)/100);future=z['실적'].isna() & z['기준전망'].notna()
    z['기준']=z['기준전망'];z.loc[future,'기준']*=factor;z['보수적']=z['기준'];z['낙관적']=z['기준'];z.loc[future,'보수적']*=max(0,1-spread/100);z.loc[future,'낙관적']*=1+spread/100
    return z

def allocate(plan,sales,field):
    """Allocate company monthly scenario via historical positive revenue shares. No double-count."""
    x=sales.loc[~sales['내부거래']].copy();x['월']=x['거래일'].dt.strftime('%Y-%m');x[field]=x[field].fillna('').replace('','미분류/공란');rows=[]
    for r in plan.to_dict('records'):
        actual=pd.notna(r['실적']);ref=r['월'] if actual else r['참조월'];total=r['기준']
        if pd.isna(total) or not ref:continue
        base=x[x['월'].eq(ref)].copy();base['단가용수량']=base['수량'].where(base['공급가액'].notna() & base['수량'].notna());base['단가용금액']=base['공급가액'].where(base['수량'].notna());a=base.groupby(field).agg(금액=('공급가액',lambda a:a.sum(min_count=1)),수량=('수량',lambda a:a.sum(min_count=1)),단가용수량=('단가용수량',lambda a:a.sum(min_count=1)),단가용금액=('단가용금액',lambda a:a.sum(min_count=1))).reset_index()
        if actual:
            for q in a.to_dict('records'):rows.append({'월':r['월'],field:q[field],'구분':'실적','매출':q['금액'],'판매수량':q['수량'],'참조월':ref})
        else:
            a=a[a['금액'].gt(0)];den=a['금액'].sum()
            if den<=0:continue
            for q in a.to_dict('records'):
                val=total*q['금액']/den;qty=val*q['단가용수량']/q['단가용금액'] if q['단가용수량']>0 and q['단가용금액']>0 else np.nan
                rows.append({'월':r['월'],field:q[field],'구분':'배분 전망','매출':val,'판매수량':qty,'참조월':ref})
    return pd.DataFrame(rows,columns=['월',field,'구분','매출','판매수량','참조월'])

def visitor_plan(visitors,sales,manifest,facility,warehouses,year,visitor_growth,spend_growth,blocked=False,allow_partial=True,asof=None):
    v=visitors[visitors['시설명'].eq(facility)].copy();v=v[~v.duplicated('월',False)];v['월']=pd.to_datetime(v['월']).dt.to_period('M');v=v.set_index('월')['입장객수']
    # Respect full daily financial coverage and missing amounts for selected scope.
    x=sales[sales['창고명'].isin(warehouses)];daily=daily_sales(x,manifest,blocked,allow_partial)
    if asof is not None:daily=daily.loc[:pd.Timestamp(asof)];v=v.loc[[m.end_time.normalize()<=pd.Timestamp(asof) for m in v.index]]
    hist=full_months(daily);rows=[]
    for m in pd.period_range(f'{year}-01',f'{year}-12',freq='M'):
        actual=hist.get(m,np.nan);ref=None
        for p in (m-12,m-24):
            if pd.notna(v.get(p,np.nan)) and v[p]>0 and pd.notna(hist.get(p,np.nan)) and hist[p]>=0:ref=p;break
        n=v.get(ref,np.nan);rev=hist.get(ref,np.nan);pp=rev/n if pd.notna(n) and n>0 else np.nan
        count=n*max(0,1+visitor_growth/100);spend=pp*max(0,1+spend_growth/100)
        rows.append({'월':str(m),'참조월':str(ref) if ref is not None else '', '기준 입장객':n,'기준 1인당 매출':pp,'예상 입장객':count,'예상 1인당 매출':spend,'실적':actual,'매출 전망':actual if pd.notna(actual) else count*spend})
    return pd.DataFrame(rows)
