"""Disjoint supplier/product reporting cohorts. No supplier sales allocation."""
import re
from collections import defaultdict
import pandas as pd
from .loader import partnerkey
from .mixed_stock import anchor_codes


def party_key(value):
    # Normalize legal entity notation, whitespace and underscores only.
    return re.sub(r'^(?:\(주\)|주식회사|㈜)|(?:\(주\)|주식회사|㈜)$','',partnerkey(value))


def analysis_scopes(purchase, master, cfg):
    """Each resolved purchased SKU belongs to exactly one scope.

    External shared models and explicitly counted models: consolidate the entire
    observed model. Other overlapping internal procurement: consolidate only
    shared SKUs, separately labelled. Distinct models are never merged just
    because their display names match. Full observed history fixes membership
    across date filters; period amounts remain filtered separately.
    """
    if purchase.empty:return {}
    p=purchase.loc[purchase['연결품목코드'].fillna('').ne('')].copy()
    p['_party']=p['거래처통합명'].fillna('').map(party_key)
    # Retain returns and zero-quantity adjustments; no second owner for aliases.
    owners=p.groupby('연결품목코드')['_party'].agg(lambda z:set(z)-{''}).to_dict()
    display=(p.loc[p['_party'].ne('')].groupby('_party')['거래처통합명'].agg(lambda z:z.value_counts().index[0]).to_dict())
    m=master.drop_duplicates('품목코드',keep=False).set_index('품목코드')
    model=m['모델번호'].fillna('').astype(str).str.strip().to_dict()
    names=m['품목명'].fillna('').astype(str).to_dict()
    def model_of(c):return model.get(c) or c
    internal={party_key(x) for x in cfg.get('internal_partners',[])}
    confirmed={model_of(c) for c in anchor_codes() if c in owners}
    external_models={model_of(c) for c,v in owners.items() if len(v-internal)>1}|confirmed
    groups=defaultdict(set)
    for c,v in owners.items():
        mo=model_of(c)
        if mo in external_models:kind,key='product',mo
        elif len(v)>1:kind,key='internal_shared',mo
        elif len(v)==1:kind,key='supplier',next(iter(v))
        else:kind,key='unknown',''
        groups[(kind,key)].add(c)
    scopes={}
    explicit={'MAPSS03':'YW아쿠아슈즈','MAPSS08':'아쿠런','MAPWN01':'방수기저귀','MAPCP02':'야구모자','MAPTB32':'여 보행기튜브','MAPTB42':'비치볼','MAPTB04':'65cm 남자튜브','MAPTB05':'70cm 여자튜브','MAPTB08':'75cm 남자튜브','MAPTB06':'70cm 남자튜브','MAPTB2311':'87cm 튜브 (겨울왕국 85CM)'}
    for (kind,key),codes in sorted(groups.items(),key=lambda x:({'product':0,'supplier':1,'internal_shared':2,'unknown':3}[x[0][0]],-len(x[1]),x[0][1])):
        if kind=='supplier':label=display[key]
        elif kind=='unknown':label='매입처 미확인 (별도)'
        else:
            name=explicit.get(key) or names.get(sorted(codes)[0]) or key
            label=f'{name} ({key}) · '+('통합상품' if kind=='product' else '내부조달 포함 공통상품')
        if label in scopes:label+=f' [{kind}:{key}]'
        parties=sorted({display.get(k,k) for c in codes for k in owners[c]})
        scopes[label]={'kind':kind,'key':key,'codes':frozenset(codes),'partners':parties}
    return scopes
