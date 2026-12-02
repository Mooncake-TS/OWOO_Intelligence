"""Read-only swimwear reporting from prepared sales and product master."""
import numpy as np
import pandas as pd
from .sales_policy import display_sales
from .analytics import coverage
from .loader import clean, namekey, partnerkey
from .flow_insights import display_name

GROUPS = ['남성 성인','여성 성인','남아','여아','미분류']
FIELDS = ['수량','공급가액']
ALIASES = {'영종도수피':'영종도 수피', '인스파이어스플래쉬베이':'인스파이어 스플래시베이', '인스파이어스플래시베이':'인스파이어 스플래시베이'}
SUB = {'남성인':'남성 성인','남성성인':'남성 성인','남성':'남성 성인','여성인':'여성 성인','여성성인':'여성 성인','여성':'여성 성인','남아':'남아','남아동':'남아','여아':'여아','여아동':'여아'}
# The raw master uses 남 성인 and 여 성인 (normalized to 남성인/여성인).

def store_name(value):
    v=str(value or '').strip()
    return ALIASES.get(namekey(v),v)


def store_options(d,cfg):
    s=d['sales']
    if s.empty:return []
    excluded={partnerkey(store_name(v)) for v in [cfg.get('hq_warehouse','본사창고(천안)'),*cfg.get('internal_partners',[]),*cfg.get('excluded_warehouses',[])]}
    return sorted({store_name(v) for v in s.loc[~s['내부거래'],'창고명'].dropna() if str(v).strip() and partnerkey(store_name(v)) not in excluded and not namekey(v).startswith('본사')})


def aggregate(frame,keys):
    if frame.empty:return pd.DataFrame(columns=[*keys,*FIELDS])
    return frame.groupby(keys,as_index=False,dropna=False)[FIELDS].sum(min_count=1)


def summary(frame,complete):
    out={f:frame[f].sum(min_count=1) if len(frame) else (0. if complete else np.nan) for f in FIELDS}
    out['평균판매단가']=out['공급가액']/out['수량'] if pd.notna(out['수량']) and out['수량']>0 else np.nan
    return out


def rows_for(frame,a,b,stores):
    return frame.loc[frame['거래일'].between(a,b)&frame['매장'].isin(stores)]


def month_data(frame,manifest,blocked,a,b):
    rows=[]
    for m in pd.period_range(a,b,freq='M'):
        lo=max(a,m.start_time);hi=min(b,m.end_time.normalize());ok=not blocked and coverage(manifest,'판매현황',lo,hi)
        x=frame.loc[frame['거래일'].between(lo,hi)]
        for g in GROUPS:
            y=x.loc[x['구분'].eq(g)];r=summary(y,ok)
            for f in FIELDS:
                if not ok:r[f]=np.nan
            rows.append({'월':str(m),'구분':g,**{f:r[f] for f in FIELDS},'상태':'미등록/불완전' if not ok else '일부 수치 누락' if y[FIELDS].isna().any().any() else '조회 완료'})
    return pd.DataFrame(rows)


def category_data(x,complete):
    g=aggregate(x,['구분']).set_index('구분').reindex(GROUPS)
    if complete:
        absent=~g.index.isin(x['구분'].unique());g.loc[absent,FIELDS]=0.
    return g.reset_index()


def product_data(x):
    if x.empty:return pd.DataFrame(columns=['구분','상품','모델',*FIELDS])
    z=x.loc[x['모델'].ne('')].copy()
    if z.empty:return pd.DataFrame(columns=['구분','상품','모델',*FIELDS])
    g=aggregate(z,['구분','모델','상품']);return g


def refine_ambiguous_swimwear(frame, master):
    """Report-only classification: exact barcode/name candidate consensus.

    Never assign a SKU, color or size. Only fill a model when every matching
    candidate has the same nonblank model; a conflicting class stays unknown.
    """
    required={'바코드','품목명','연결품목코드','연결상태','구분','모델번호'}
    if not required <= set(frame) or not {'바코드','품목명','대분류','소분류','모델번호'} <= set(master):
        return frame
    mask=frame['구분'].eq('미분류') & frame['연결품목코드'].map(clean).eq('') & frame['연결상태'].eq('중복 바코드')
    if not mask.any():return frame
    m=master[['바코드','품목명','대분류','소분류','모델번호']].copy()
    m['bc']=m['바코드'].map(clean);m['nm']=m['품목명'].map(namekey)
    m=m.loc[m['bc'].ne('') & m['nm'].ne('') & m['bc'].duplicated(False)].copy()
    m['major']=m['대분류'].map(namekey);m['group']=m['소분류'].map(namekey).map(SUB).fillna('');m['model']=m['모델번호'].map(clean)
    rules={}
    for key,g in m.groupby(['bc','nm']):
        groups=set(g['group']);models=set(g['model'])
        if set(g['major'])=={'수영복'} and len(groups)==1 and '' not in groups:
            rules[key]=(next(iter(groups)),next(iter(models)) if len(models)==1 and '' not in models else '')
    for idx,bc,nm in zip(frame.index[mask],frame.loc[mask,'바코드'].map(clean),frame.loc[mask,'품목명'].map(namekey)):
        rule=rules.get((bc,nm))
        if rule is None:continue
        frame.at[idx,'구분']=rule[0]
        if rule[1] and not clean(frame.at[idx,'모델번호']):frame.at[idx,'모델번호']=rule[1]
    return frame


def build_swimwear(d,cfg,a,b,stores=None):
    a,b=pd.Timestamp(a).normalize(),pd.Timestamp(b).normalize()
    if a>b:raise ValueError('조회기간 역전')
    manifest=d['manifest']; blocked='sales' in d['blocked']; options=store_options(d,cfg)
    stores=options if stores is None else list(stores)
    s=display_sales(d['sales'])
    cols=['거래일','매장','구분','모델','상품',*FIELDS]
    unresolved=0; excluded_rows=0
    if s.empty:
        frame=pd.DataFrame(columns=cols)
    else:
        scope=s.loc[~s['내부거래']].copy()
        scope['매장']=scope['창고명'].map(store_name)
        dates=scope['거래일'].between(a,b)
        unresolved=int((dates&scope['매장'].isin(stores)&scope['대분류'].fillna('').eq('')).sum())
        excluded_rows=int((dates&~scope['매장'].isin(stores)&scope['대분류'].eq('수영복')).sum())
        frame=scope.loc[scope['대분류'].map(namekey).eq('수영복')&scope['매장'].isin(stores)].copy()
        frame['구분']=frame['소분류'].map(namekey).map(SUB).fillna('미분류')
        frame=refine_ambiguous_swimwear(frame,d['master'])
        m=d['master'].drop_duplicates('품목코드',keep=False).set_index('품목코드')
        # Use canonical model names from master, not the first sold size.
        master=m.loc[m['대분류'].map(namekey).eq('수영복')].copy()
        master['구분']=master['소분류'].map(namekey).map(SUB).fillna('미분류')
        master['모델']=master['모델번호'].fillna('').astype(str).str.strip()
        master.loc[master['모델'].eq(''),'모델']=master.index[master['모델'].eq('')]
        master['상품']=[display_name(n,v) for n,v in zip(master['품목명'].fillna(''),master['SIZE'].fillna(''))]
        names=master.groupby(['구분','모델'])['상품'].agg(lambda q: sorted(q.tolist(),key=lambda v:(-q.eq(v).sum(),len(v),v))[0])
        names=names.reset_index();names['상품']=names['상품'].where(names['상품'].ne(''),names['모델'])
        dup=names['상품'].duplicated(False);names.loc[dup,'상품']=names.loc[dup,'상품']+' ('+names.loc[dup,'모델']+')'
        frame['모델']=frame['모델번호'].fillna('').astype(str).str.strip()
        missing=frame['모델'].eq('');frame.loc[missing,'모델']=frame.loc[missing,'연결품목코드'].fillna('')
        frame=frame.merge(names,on=['구분','모델'],how='left',validate='many_to_one');frame['상품']=frame['상품'].fillna(frame['모델']);frame=frame[cols]
    current=rows_for(frame,a,b,stores);pa=a-pd.DateOffset(years=1);pb=b-pd.DateOffset(years=1)
    previous=rows_for(frame,pa,pb,stores)
    complete=not blocked and coverage(manifest,'판매현황',a,b);prior_complete=not blocked and coverage(manifest,'판매현황',pa,pb)
    # Aggregate only once; details are compact, not raw transactions in cache.
    detail={}
    for store in stores:
        x=current.loc[current['매장'].eq(store)];y=previous.loc[previous['매장'].eq(store)]
        detail[store]={'total':summary(x,complete),'prior':summary(y,prior_complete),'categories':category_data(x,complete),'prior_categories':category_data(y,prior_complete),'monthly':month_data(x,manifest,blocked,a,b),'products':product_data(x),'missing':{f:int(x[f].isna().sum()) for f in FIELDS},'prior_missing':{f:int(y[f].isna().sum()) for f in FIELDS}}
    return {'total':summary(current,complete),'prior':summary(previous,prior_complete),'categories':category_data(current,complete),'prior_categories':category_data(previous,prior_complete),'stores':aggregate(current,['매장']),'store_groups':aggregate(current,['매장','구분']),'monthly':month_data(current,manifest,blocked,a,b),'products':product_data(current),'detail':detail,'complete':complete,'prior_complete':prior_complete,'prior_period':(pa,pb),'missing':{f:int(current[f].isna().sum()) for f in FIELDS},'prior_missing':{f:int(previous[f].isna().sum()) for f in FIELDS},'unresolved':unresolved,'excluded_rows':excluded_rows,'unranked':int(current['모델'].eq('').sum()),'store_options':options}
