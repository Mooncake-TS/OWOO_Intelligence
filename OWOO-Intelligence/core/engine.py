from __future__ import annotations
import pandas as pd
import numpy as np
from .loader import clean,namekey,partnerkey,load,issue
from .analytics import coverage


def link(df,master):
    if df.empty:return df.copy()
    out=df.copy();out['연결품목코드']='';out['연결상태']='미등록';out['연결후보수']=0
    if master.empty:
        out['연결상태']='마스터 없음';return out
    m=master.copy();m['품명키']=m['품목명'].map(namekey);m['품목코드']=m['품목코드'].map(clean);m['바코드']=m['바코드'].map(clean)
    uni=m.loc[~m['품목코드'].duplicated(False)].set_index('품목코드');bc=m[m['바코드'].ne('')];counts=bc.groupby('바코드')['품목코드'].nunique();unique=bc[~bc['바코드'].duplicated(False)].set_index('바코드');pair=bc[~bc.duplicated(['바코드','품명키'],False)].set_index(['바코드','품명키'])
    if '품목코드' in out:
        a=out['품목코드'].map(clean);ok=a.isin(uni.index);out.loc[ok,'연결품목코드']=a[ok];out.loc[ok,'연결상태']='품목코드';out.loc[ok,'연결후보수']=1
        dup=a.isin(m.loc[m['품목코드'].duplicated(False),'품목코드']);out.loc[dup,'연결상태']='품목코드 중복'
    eligible=out['품목코드'].map(clean).eq('') if '품목코드' in out else pd.Series(True,index=out.index)
    if '바코드' in out:
        b=out['바코드'].map(clean);out.loc[eligible,'연결후보수']=b[eligible].map(counts).fillna(0).astype(int)
        ok=eligible & b.isin(unique.index) & b.map(counts).eq(1)
        out.loc[ok,'연결품목코드']=b[ok].map(unique['품목코드']);out.loc[ok,'연결상태']='바코드'
        amb=eligible & b.map(counts).gt(1);out.loc[amb,'연결상태']='중복 바코드';out.loc[eligible & b.eq(''),'연결상태']='바코드 공란'
        if '품목명' in out and amb.any():
            keys=pd.MultiIndex.from_arrays([b[amb],out.loc[amb,'품목명'].map(namekey)]);v=pair['품목코드'].reindex(keys);v.index=out.index[amb];v=v[v.notna()];out.loc[v.index,'연결품목코드']=v;out.loc[v.index,'연결상태']='바코드+품명'
    # A duplicated SKU cannot be a resolved identity.
    bad=out['연결품목코드'].ne('') & ~out['연결품목코드'].isin(uni.index);out.loc[bad,'연결품목코드']='';out.loc[bad,'연결상태']='품목코드 중복'
    for f in ['모델번호','COLOR','SIZE','대분류','소분류']:
        if f in uni:
            out[f]=out['연결품목코드'].map(uni[f]).fillna('')
            if '바코드' in out:
                con=bc.groupby('바코드')[f].agg(['first','nunique']);con=con.loc[con['nunique'].eq(1)&con['first'].ne(''),'first'];mask=eligible & out['연결상태'].eq('중복 바코드');out.loc[mask,f]=out.loc[mask,'바코드'].map(con).fillna('')
    return out


def prepare(root,cfg,progress=None):
    d=load(root,progress=progress);m=d['master'];issues=d['issues'];internal={partnerkey(x) for x in cfg['internal_partners']}
    if not m.empty:
        for field in ['품목코드','바코드']:
            dup=m.loc[m[field].ne('') & m[field].duplicated(False),field].nunique()
            if dup:issue(issues,'master','',field+' 중복','중복 그룹 수',int(dup),'오류' if field=='품목코드' else '주의')
        for f in ['바코드','대분류','소분류']:
            n=m[f].eq('').sum()
            if n:issue(issues,'master','',f+' 공란','공란 품목 수',int(n))
    for i,k in enumerate(('purchase','sales','transfer','self_use','disposal','stock','adjustment')):
        if progress:progress(.78+.20*i/7,f'상품 연결 및 거래 분류 · {i+1}/7')
        d[k]=link(d[k],m);x=d[k]
        if x.empty:continue
        for col in ('창고명','출고창고명','입고창고명'):
            if col in x:x[col]=x[col].map(lambda v:cfg['warehouse_aliases'].get(clean(v),clean(v)))
        if k in ('purchase','sales'):
            x['내부거래']=x['거래처명'].map(partnerkey).isin(internal)
            x['거래처통합명']=x['거래처명'].map(lambda n: {'영우총판':'영우 총판','영우온라인':'영우 온라인'}.get(partnerkey(n),clean(n)))
            x['거래유형']=np.where(x['내부거래'],'내부 조달' if k=='purchase' else '내부 반출','외부 직접 매입' if k=='purchase' else '외부 정상 판매')
            x['실제단가']=x['공급가액'].div(x['수량'].where(x['수량'].ne(0)))
            if k=='purchase':
                valid=x['수량'].gt(0)&x['공급가액'].gt(0)&x['연결품목코드'].ne('')
                ref=x.loc[valid & ~x['내부거래']].groupby('연결품목코드')['실제단가'].median();ratio=x['실제단가'].div(x['연결품목코드'].map(ref))
                x['원가검토']=~valid | (ratio.lt(1-cfg['cost_review_ratio'])|ratio.gt(1+cfg['cost_review_ratio']))
                x['원가상태']=np.where(x['원가검토'],'검토 필요',np.where(x['내부거래'] & ratio.isna(),'내부 원가 비교기준 없음','비교상 특이사항 없음'))
        if k!='stock':
            n=x['연결품목코드'].eq('').sum()
            if n:issue(issues,k,'','미연결','고유 품목코드 미확정 행',int(n))
    w=set()
    for k in ('sales','stock','transfer','self_use'):
        for col in ('창고명','출고창고명','입고창고명'):
            if col in d[k]:w.update(d[k][col].unique())
    w.discard('');d['warehouses']=sorted(w)
    if any(partnerkey(n) in internal for n in w):issue(issues,'stock','','부서범위','내부 부서명과 일치하는 창고 존재. 테마팀 범위 및 이관 중복 확인 필요')
    if not cfg['warehouse_scope_confirmed']:issue(issues,'stock','','범위미확정','재고수불·발주 확정 금지: 창고 범위 미확정')
    if not d['visitors'].empty:
        v=d['visitors'];du=v.duplicated(['월','시설명'],False)
        if du.any():issue(issues,'visitors','','입장객 중복','월/시설 중복 행은 임의 합산 금지',int(du.sum()))
    from .sales_policy import apply_sales_policy
    d=apply_sales_policy(d,cfg,issues)
    d['issues']=pd.DataFrame(issues,columns=['자료','파일','유형','내용','건수','상태'])
    if progress:progress(1.0,'자료 검증 완료')
    return d


def purchase_prices(x):
    if x.empty:return pd.DataFrame()
    x=x.loc[x['수량'].gt(0)&x['공급가액'].gt(0)&x['연결품목코드'].ne('')].copy()
    if x.empty:return pd.DataFrame()
    a=x.groupby(['연결품목코드','거래유형'],as_index=False).agg(입고수량=('수량','sum'),입고금액=('공급가액','sum'),검토행=('원가검토','sum'))
    b=x.groupby('연결품목코드',as_index=False).agg(입고수량=('수량','sum'),입고금액=('공급가액','sum'),검토행=('원가검토','sum'));b['거래유형']='전체 조달'
    out=pd.concat([a,b],ignore_index=True);out['참고가중단가']=out['입고금액']/out['입고수량'];return out


def reconcile(d,cfg):
    """Provisional balance; never treated as a validated inventory ledger."""
    stock=d['stock'];rows=[]
    if stock.empty or any(d[k].empty for k in ['purchase','sales','transfer','self_use','disposal']):return pd.DataFrame()
    excluded=set(cfg['excluded_warehouses']);s=stock.loc[~stock['창고명'].isin(excluded)];days=sorted(s['기준일'].unique());hq=cfg['hq_warehouse']
    for a,b in zip(days,days[1:]):
        s0=s.loc[s['기준일'].eq(a)];s1=s.loc[s['기준일'].eq(b)];w0=set(s0['창고명']);w1=set(s1['창고명'])
        def tx(k):
            x=d.get('erp_sales',d['sales']) if k=='sales' else d.get(k,pd.DataFrame());return x.loc[x['거래일'].gt(a)&x['거래일'].le(b)] if not x.empty else x
        def group(x,col='수량'):return x.groupby('품목코드')[col].sum(min_count=1)
        parts={'기초':group(s0,'재고수량'),'기말':group(s1,'재고수량')}
        for k,label in [('purchase','조달'),('sales','반출'),('self_use','자가사용'),('disposal','폐기')]:
            x=tx(k).copy()
            if k=='purchase' and hq in excluded:x=x.iloc[:0]
            if '창고명' in x:x=x.loc[~x['창고명'].isin(excluded)]
            x['품목코드']=x['연결품목코드'];x=x[x['품목코드'].ne('')];parts[label]=group(x)
        adj=tx('adjustment');
        if not adj.empty:
            adj=adj.loc[~adj['창고명'].isin(excluded)].copy();adj['품목코드']=adj['연결품목코드'];parts['재고조정']=group(adj[adj['품목코드'].ne('')])
        else:parts['재고조정']=pd.Series(dtype=float)
        t=tx('transfer').copy();t['품목코드']=t['연결품목코드'];t=t[t['품목코드'].ne('')];f=~t['출고창고명'].isin(excluded);to=~t['입고창고명'].isin(excluded)
        parts['이동입고']=group(t[to]);parts['이동출고']=group(t[f]);r=pd.DataFrame(parts).fillna(0);r['계산기말']=r['기초']+r['조달']-r['반출']-r['자가사용']-r['폐기']+r['재고조정']+r['이동입고']-r['이동출고'];r['차이']=r['기말']-r['계산기말'];r['시작']=a;r['종료']=b;r['창고구성변동']=w0!=w1
        r['조정조회확인']=coverage(d['manifest'],'재고조정',pd.Timestamp(a)+pd.Timedelta(days=1),b) if 'manifest' in d else False; r['판정']='잠정 · 미연결/범위/기간/조정자료 검토';rows.append(r.reset_index(names='품목코드'))
    return pd.concat(rows,ignore_index=True) if rows else pd.DataFrame()
