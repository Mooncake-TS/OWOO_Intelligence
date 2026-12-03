"""Read-only retail reporting; visitor efficiency on matched full-month scopes."""
import numpy as np
import pandas as pd
from .sales_policy import display_sales, actual_retail_sales
from .analytics import coverage
from .loader import clean, namekey
from .swimwear import store_name, store_options
from .supplier_inventory import candy_codes
from .flow_insights import display_name

# Explicit observed aliases, never fuzzy-match different facilities.
FACILITIES={
 '아산 스파비스':'아산스파비스','부천 웅진플레이도시':'부천웅진',
 '경주 강동워터파크':'강동워터파크','김해 롯데워터파크':'김해롯데',
 '부산 클럽디오아시스':'클럽디오아시스(LCT)','하남 아쿠아필드':'하남 아쿠아필드',
 '안성 아쿠아필드':'안성 아쿠아필드','장암 아일랜드캐슬':'장암 아일랜드캐슬',
 '부여 롯데리조트':'부여롯데','제주 오레브핫스프링':'오레브핫스프링',
 '영종도 스플래쉬베이':'인스파이어 스플래시베이','제천 해브나인':'제천리솜',
 '덕산 스플라스':'스플라스리솜(19년)',
}
FIELDS=['수량','공급가액']
EDIBLE_CANDY={'CANDY01ZZZ000','FOOD002ZZZ000','ROLY001ZZZ002'}
EDIBLE_NAMES={namekey(n) for n in ['막대사탕_캔디','솜사탕','롤리폴리 중량캔디']}

def mapping_options(d,cfg,stores):
    v=d['visitors']; names=sorted(set(v['시설명'].map(clean))-{''}) if not v.empty else []
    # One facility may not be reused for separate store denominators. Explicit
    # overrides for grouped facilities need manual confirmation, not duplication.
    candidates={s:[] for s in stores}
    overrides=cfg.get('visitor_mapping',{})
    for f in names:
        if f in overrides:
            wh=overrides[f];wh=wh if isinstance(wh,list) else [wh]
            matches=[s for s in stores if s in {store_name(w) for w in wh}]
        else:
            key=namekey(FACILITIES.get(f,f));matches=[s for s in stores if namekey(s)==key]
        if len(matches)==1:candidates[matches[0]].append(f)
    return {s:fs[0] for s,fs in candidates.items() if len(fs)==1}

def aggregate(x,keys):
    if x.empty:return pd.DataFrame(columns=[*keys,*FIELDS])
    return x.groupby(keys,dropna=False,as_index=False)[FIELDS].sum(min_count=1)

def stats(x,ok):
    out={f:x[f].sum(min_count=1) if len(x) else (0. if ok else np.nan) for f in FIELDS}
    out['수량대응매출']=x['수량대응매출'].sum(min_count=1) if len(x) else (0. if ok else np.nan)
    paired=x.loc[x['수량'].notna() & x['수량대응매출'].notna()];q=paired['수량'].sum(min_count=1);r=paired['수량대응매출'].sum(min_count=1);out['평균판매단가']=r/q if pd.notna(q) and q>0 else np.nan
    return out

def growth(cur,prev):
    return cur/prev-1 if pd.notna(cur) and pd.notna(prev) and prev>0 else np.nan

def _sum_valid(z,col):
    return z[col].sum(min_count=1) if len(z) else np.nan

def efficiency(m):
    # Current efficiency and comparison use separate, explicitly labelled scopes.
    current=m.loc[m['효율가능']].copy();pairs=m.loc[m['효율가능']&m['전년효율가능']].copy()
    # For comparisons, the exact same store-month rows on each side.
    v=_sum_valid(current,'입장객');r=_sum_valid(current,'매출');q=_sum_valid(current,'판매수량') if current['판매수량'].notna().all() else np.nan
    pv=_sum_valid(pairs,'전년입장객');cv=_sum_valid(pairs,'입장객');pr=_sum_valid(pairs,'전년매출');cr=_sum_valid(pairs,'매출')
    pq=_sum_valid(pairs,'전년판매수량') if pairs['전년판매수량'].notna().all() else np.nan;cq=_sum_valid(pairs,'판매수량') if pairs['판매수량'].notna().all() else np.nan
    p_rate=pr/pv if pd.notna(pv) and pv>0 else np.nan
    c_rate=cr/cv if pd.notna(cv) and cv>0 else np.nan
    # Exact two-factor bridge: prior rate × visitor change; current visitors × rate change.
    traffic=(cv-pv)*p_rate;yield_effect=cv*(c_rate-p_rate)
    return {'입장객':v,'대응매출':r,'대응수량':q,'1인당 매출':r/v if pd.notna(v) and v>0 else np.nan,
            '천명당 판매량':q/v*1000 if pd.notna(v) and v>0 else np.nan,
            '효율개월':len(current),'비교개월':len(pairs),'비교매장':pairs['매장'].nunique(),
            '비교전년매출':pr,'비교금년매출':cr,'비교전년입장객':pv,'비교금년입장객':cv,
            '비교전년단가':p_rate,'비교금년단가':c_rate,'매출증감':cr-pr,'입장객효과':traffic,'판매효율효과':yield_effect,
            '입장객증감률':growth(cv,pv),'효율증감률':growth(c_rate,p_rate),'대응매출증감률':growth(cr,pr),
            '비교전년수량':pq,'비교금년수량':cq,'효율잠정개월':int(current['금액누락'].gt(0).sum()),'비교잠정개월':int((pairs['금액누락'].gt(0)|pairs['전년금액누락'].gt(0)).sum())}

def build_store_performance(d,cfg,a,b,stores=None,exclude_candy=True,visitor_map=None,strict=False):
    a,b=pd.Timestamp(a).normalize(),pd.Timestamp(b).normalize()
    if a>b:raise ValueError('조회기간 역전')
    pa,pb=a-pd.DateOffset(years=1),b-pd.DateOffset(years=1)
    options=store_options(d,cfg);stores=list(dict.fromkeys(options if stores is None else stores));stores=[s for s in stores if s in options]
    m=d['master'];s=display_sales(actual_retail_sales(d));mf=d['manifest'];blocked='sales' in d['blocked']
    v=d['visitors']; mapping=mapping_options(d,cfg,options) if visitor_map is None else dict(visitor_map)
    # Reject a repeated facility rather than counting the same visitors twice.
    allowed=set(v['시설명']) if not v.empty else set();mapping={k:f for k,f in mapping.items() if k in stores and f in allowed and list(mapping.values()).count(f)==1}
    v=v.copy() if not v.empty else pd.DataFrame(columns=['시설명','월','입장객수']);v['월']=pd.to_datetime(v['월']).dt.to_period('M')
    v=v.loc[~v.duplicated(['시설명','월'],False)] if not v.empty else v
    vv=v.set_index(['시설명','월'])['입장객수'] if not v.empty else pd.Series(dtype=float)
    x=s.loc[~s['내부거래']].copy();x['매장']=x['창고명'].map(store_name);x=x.loc[x['매장'].isin(stores)].copy()
    x['대분류']=x['대분류'].map(clean).replace('','미분류');x.loc[x['소분류'].map(namekey).eq('자판기'),'대분류']='자판기';x['모델']=x['모델번호'].map(clean)
    x.loc[x['모델'].eq(''),'모델']=x.loc[x['모델'].eq(''),'연결품목코드'].map(clean)
    candy=x['연결품목코드'].isin(candy_codes(m)|EDIBLE_CANDY)|x['소분류'].map(namekey).eq('사탕')|x.get('품목명',pd.Series('',index=x.index)).map(namekey).isin(EDIBLE_NAMES)
    x['수량대응매출']=x['공급가액']
    aggregate_vending=x.get('매출구분',pd.Series('',index=x.index)).eq('자판기 확정매출')
    x.loc[aggregate_vending,['수량','수량대응매출']]=0.
    if exclude_candy:x.loc[candy,['수량','수량대응매출']]=0.
    current=x.loc[x['거래일'].between(a,b)];prior=x.loc[x['거래일'].between(pa,pb)]
    complete=not blocked and coverage(mf,'판매현황',a,b);prior_complete=not blocked and coverage(mf,'판매현황',pa,pb)
    months=list(pd.period_range(a,b,freq='M')); rows=[]
    for month in months:
        lo=max(a,month.start_time);hi=min(b,month.end_time.normalize());prev=month-12
        plo=max(pa,prev.start_time);phi=min(pb,prev.end_time.normalize())
        full=lo==month.start_time and hi==month.end_time.normalize();pfull=plo==prev.start_time and phi==prev.end_time.normalize()
        ok=not blocked and coverage(mf,'판매현황',lo,hi);pok=not blocked and coverage(mf,'판매현황',plo,phi)
        cm=current.loc[current['거래일'].between(lo,hi)];pm=prior.loc[prior['거래일'].between(plo,phi)]
        for store in stores:
            c=cm.loc[cm['매장'].eq(store)];p=pm.loc[pm['매장'].eq(store)];cs=stats(c,ok);ps=stats(p,pok)
            cv=vv.get((mapping.get(store,''),month),np.nan) if full else np.nan;pv=vv.get((mapping.get(store,''),prev),np.nan) if pfull else np.nan
            # Positive visitor count and complete money, plus an observed transaction.
            # Zero visitor count is retained for data display but never a denominator.
            cok=bool(ok and full and pd.notna(cv) and cv>0 and len(c)>0 and (not strict or c['공급가액'].notna().all()) and pd.notna(cs['공급가액']) and cs['공급가액']>=0)
            ppok=bool(pok and pfull and pd.notna(pv) and pv>0 and len(p)>0 and (not strict or p['공급가액'].notna().all()) and pd.notna(ps['공급가액']) and ps['공급가액']>=0)
            rows.append({'매장':store,'월':str(month),'전년월':str(prev),'매출':cs['공급가액'] if ok else np.nan,'전년매출':ps['공급가액'] if pok else np.nan,'판매수량':cs['수량'] if ok and c['수량'].notna().all() else np.nan,'전년판매수량':ps['수량'] if pok and p['수량'].notna().all() else np.nan,'입장객':cv,'전년입장객':pv,'효율가능':cok,'전년효율가능':ppok,'1인당 매출':cs['공급가액']/cv if cok else np.nan,'전년1인당 매출':ps['공급가액']/pv if ppok else np.nan,'금액누락':int(c['공급가액'].isna().sum()),'전년금액누락':int(p['공급가액'].isna().sum()),'상태':'미등록' if not ok else '일부 금액 누락' if c['공급가액'].isna().any() else '판매기록 없음' if c.empty else '조회 완료'})
    cols=['매장','월','전년월','매출','전년매출','판매수량','전년판매수량','입장객','전년입장객','효율가능','전년효율가능','1인당 매출','전년1인당 매출','금액누락','전년금액누락','상태']
    monthly=pd.DataFrame(rows,columns=cols);monthly['효율가능']=monthly['효율가능'].astype(bool);monthly['전년효율가능']=monthly['전년효율가능'].astype(bool)
    # Canonical product name, not arbitrary first sold size; distinct categories remain separate.
    master=m.drop_duplicates('품목코드',keep=False).copy();master['모델']=master['모델번호'].map(clean);master.loc[master['모델'].eq(''),'모델']=master.loc[master['모델'].eq(''),'품목코드'].map(clean);master['대분류']=master['대분류'].map(clean).replace('','미분류');master.loc[master['소분류'].map(namekey).eq('자판기'),'대분류']='자판기';master['상품']=[display_name(n,z) for n,z in zip(master['품목명'],master['SIZE'])]
    names=master.groupby(['대분류','모델'])['상품'].agg(lambda z:z.value_counts().index[0]).reset_index();names['상품']=names['상품'].where(names['상품'].ne(''),names['모델']);du=names['상품'].duplicated(False);names.loc[du,'상품']=names.loc[du,'상품']+' ('+names.loc[du,'모델']+')'
    def products(q):
        out=aggregate(q.loc[q['모델'].ne('')],['대분류','모델']);out=out.merge(names,on=['대분류','모델'],how='left',validate='many_to_one');out['상품']=out['상품'].fillna(out['모델']);return out
    def categories(c,p):
        q=aggregate(c,['대분류']).merge(aggregate(p,['대분류']),on='대분류',how='outer',suffixes=('','_전년'),indicator=True)
        if complete:q.loc[q['_merge'].eq('right_only'),FIELDS]=0.
        if prior_complete:q.loc[q['_merge'].eq('left_only'),[f+'_전년' for f in FIELDS]]=0.
        q['증감금액']=q['공급가액']-q['공급가액_전년'] if complete and prior_complete and len(c)>0 and len(p)>0 and (not strict or (c['공급가액'].notna().all() and p['공급가액'].notna().all())) else np.nan
        return q.drop(columns='_merge')
    detail={};rank=[]
    for store in stores:
        c=current.loc[current['매장'].eq(store)];p=prior.loc[prior['매장'].eq(store)];sm=monthly.loc[monthly['매장'].eq(store)];ct=stats(c,complete);pt=stats(p,prior_complete);ef=efficiency(sm)
        comparable=complete and prior_complete and len(c)>0 and len(p)>0 and (not strict or (c['공급가액'].notna().all() and p['공급가액'].notna().all()))
        yoy=growth(ct['공급가액'],pt['공급가액']) if comparable else np.nan
        missing={f:int(c[f].isna().sum()) for f in FIELDS};pmissing={f:int(p[f].isna().sum()) for f in FIELDS}
        detail[store]={'total':ct,'prior':pt,'monthly':sm,'efficiency':ef,'categories':categories(c,p),'products':products(c),'missing':missing,'prior_missing':pmissing,'rows':len(c),'prior_rows':len(p),'yoy':yoy}
        rank.append({'매장':store,**ct,'전년매출':pt['공급가액'],'매출증감률':yoy,'매출증감':ct['공급가액']-pt['공급가액'] if comparable else np.nan,'기록수':len(c),'전년기록수':len(p),'금액누락':missing['공급가액'],'전년금액누락':pmissing['공급가액'],'시설':mapping.get(store,''),**ef})
    return {'vending':current.loc[current.get('매출구분',pd.Series('',index=current.index)).isin(['자판기 확정매출','자판기 간주매출']),'공급가액'].sum(min_count=1) if '매출구분' in current else None,'total':stats(current,complete),'prior':stats(prior,prior_complete),'monthly':monthly,'stores':pd.DataFrame(rank),'detail':detail,'categories':categories(current,prior),'products':products(current),'efficiency':efficiency(monthly),'mapping':mapping,'options':options,'complete':complete,'prior_complete':prior_complete,'strict':strict,'prior_period':(pa,pb),'missing':{f:int(current[f].isna().sum()) for f in FIELDS},'prior_missing':{f:int(prior[f].isna().sum()) for f in FIELDS},'candy_qty':s.loc[current.index.intersection(x.index[candy]),'수량'].sum(min_count=1) if len(current.index.intersection(x.index[candy])) else 0.,'unranked':int(current['모델'].eq('').sum()),'unclassified':int(current['대분류'].eq('미분류').sum())}
