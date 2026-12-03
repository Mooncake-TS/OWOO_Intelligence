"""Dated physical stock anchors; never overwrite ERP source or invent historical supplier identity.
Forward allocation is an explicitly provisional scenario, not lot-level tracking.
"""
from collections import defaultdict
import numpy as np
import pandas as pd
from .loader import partnerkey
from .analytics import coverage, supplier_sets
from .sales_policy import display_field

DAY=pd.Timestamp('2026-11-30')
DIO='(주)디오코리아'; KI='주식회사 기영물산'; MP='엠팩'; DIKO='주식회사 디코랜드'; WIN='위니코니(주)'; DICAP='(주)디카팩'; LIN='린 레포츠'; MAN='만수르컴퍼니(부산모자)'; UNKNOWN='출처 미확인'; GAP='재고차이/미확인'
# 12/2 count + 12/1 shipment reversal; 160 J1 94 not assigned to MAPSS03 (identity unconfirmed).
YW=[[0,20,90],[15,125,90],[0,200,270],[2,349,300],[147,450,240],[3,365,420],[0,744,780],[838,2280,1320],[968,2729,1770],[1060,1920,1350],[670,1979,1646],[1376,1864,1500],[1663,1050,719],[5,0,290]]
FIXED={f'MAPSS03ZZZ{size}':dict(zip([DIO,KI,MP],row)) for size,row in zip(range(160,291,10),YW)}
FIXED.update({f'MAPSS08ZZZ{size}':{DICAP:13 if size==270 else 0} for size in range(160,291,10)})
# Exact whole HQ quantity unknown for these products: only supplier attribution confirmed.
ALL_HQ={'MAPWN01L':LIN,'MAPWN01XL':LIN,'MAPWN012XL':LIN,'MAPCP02ZZZ000':MAN,'MAPTB04ZZZ065':DIKO}
PARTIAL={'MAPTB32ZZZ000':{DIKO:32},'MAPTB42ZZZ000':{'도매꾹':315},'MAPTB05ZZZ070':{DIKO:16},'MAPTB08ZZZ075':{DIKO:64},'MAPTB06ZZZ070':{WIN:10},'MAPTB2311ZZZ087':{DIKO:104}}
PENDING='제이원 160사이즈 94개: 정확한 품목코드 미확정, 자동 반영 제외'
KINDS={'purchase':'매입현황','sales':'판매현황','transfer':'창고이동','self_use':'자가사용','disposal':'폐기현황'}

def anchor_codes():return set(FIXED)|set(ALL_HQ)|set(PARTIAL)

def physical_targets(code,erp_hq,balances):
    """Known supplier totals exact; unknown remainder kept separate (not assumed sold).
    For partial count only ERP total is a reference, not a physical count.
    """
    if code in FIXED:return FIXED[code].copy(),'실사 확정'
    if code in ALL_HQ:
        return ({ALL_HQ[code]:float(erp_hq)},'업체 확정 · 수량 ERP') if pd.notna(erp_hq) and erp_hq>=0 else ({},'ERP 수량 미확정')
    if code in PARTIAL:
        out=PARTIAL[code].copy()
        remainder=max(0,float(erp_hq)-sum(out.values())) if pd.notna(erp_hq) else 0
        # Do not assign an uncounted remainder to a specific supplier.
        if remainder:out[UNKNOWN]=remainder
        return out,'일부 실사 · 잔여 ERP 미귀속'
    return {},''

def _sum(f,field):
    if f.empty:return 0.
    return f[field].sum(min_count=1)

def _part(f,codes,a,b):
    if f.empty or '연결품목코드' not in f:return f.iloc[:0]
    return f.loc[f['연결품목코드'].isin(codes)&f['거래일'].between(a,b)]

def _take(bal,q,weights=None):
    """Weighted allocation capped by actual simulated stock; deficit remains unknown."""
    out=defaultdict(float);left=float(q);weights=weights or {}
    while left>1e-7:
        eligible={k:v for k,v in bal.items() if v>1e-7}
        if not eligible:out[GAP]+=left;break
        w={k:v*weights.get(k,1.) for k,v in eligible.items()};den=sum(w.values())
        if den<=0:w=eligible;den=sum(w.values())
        removed=0.
        for k,v in eligible.items():
            take=min(v,left*w[k]/den);bal[k]-=take;out[k]+=take;removed+=take
        if removed<=1e-8:out[GAP]+=left;break
        left-=removed
    return out

def _simulate(events,initial,hq,a,b,weights=None):
    balances=defaultdict(lambda:defaultdict(float))
    for wh,q in initial.items():balances[wh][UNKNOWN]=max(0.,q)
    sold=defaultdict(float);gross=defaultdict(float);net=defaultdict(float);cost=defaultdict(float);cost_q=defaultdict(float);moves=defaultdict(float);missing_amount=defaultdict(float);shortage=0.;negative_open=sum(max(-v,0) for v in initial.values());price_sums=defaultdict(float);price_qty=defaultdict(float)
    for day,kind,wh,dest,party,q,g,n,unit in events:
        active=a<=day<=b
        if kind=='purchase':
            if q>=0:
                balances[wh][party]+=q
                if pd.notna(unit) and unit>0:price_sums[party]+=unit*q;price_qty[party]+=q
            else:
                # Purchase return explicitly identifies supplier; no borrowing other brands.
                t=min(balances[wh][party],-q);balances[wh][party]-=t;shortage+=-q-t
            continue
        if q<0:
            # Customer return / adjustment cannot be attributed to a source.
            balances[wh][UNKNOWN]+=-q
            if active and kind=='sale':
                sold[UNKNOWN]+=q
                if pd.notna(g):gross[UNKNOWN]+=g
                else:missing_amount[UNKNOWN]+=-q
                if pd.notna(n):net[UNKNOWN]+=n
            continue
        if q==0:
            if active and kind=='sale':
                if pd.notna(g):gross[UNKNOWN]+=g
                if pd.notna(n):net[UNKNOWN]+=n
                sold[UNKNOWN]+=0
            continue
        if kind=='disposal' and not wh:
            # ERP disposal has no warehouse; allocate across positive available stock, not HQ by fiat.
            allbal={(w,k):v for w,z in balances.items() for k,v in z.items() if v>0}
            taken=_take(allbal,q);shortage+=taken.get(GAP,0)
            for key,v in taken.items():
                if key!=GAP:balances[key[0]][key[1]]-=v
            continue
        taken=_take(balances[wh],q,weights if wh==hq else None);shortage+=taken.get(GAP,0)
        if kind=='transfer':
            for party,v in taken.items():balances[dest][party]+=v
            if wh==hq and active:
                for party,v in taken.items():moves[party]+=v
            if dest==hq and active:
                for party,v in taken.items():moves[party]-=v
        elif kind=='sale' and active:
            for party,v in taken.items():
                sold[party]+=v
                if pd.notna(g):gross[party]+=g*v/q
                else:missing_amount[party]+=v
                if pd.notna(n):net[party]+=n*v/q
                if price_qty[party]>0:cost[party]+=v*price_sums[party]/price_qty[party];cost_q[party]+=v
    return balances,sold,gross,net,cost,cost_q,moves,missing_amount,shortage,negative_open

def _events_for(code,frames,hq):
    events=[]
    for kind,f in frames.items():
        z=f.loc[f['연결품목코드'].eq(code)] if not f.empty else f
        for r in z.to_dict('records'):
            q=r.get('수량');day=r.get('거래일')
            if pd.isna(day):continue
            if pd.isna(q):
                if kind=='sales':q=0.
                else:continue
            wh=r.get('창고명','') or '';dest='';party=r.get('거래처통합명','') or UNKNOWN;g=n=unit=np.nan
            if kind=='purchase':wh=hq;unit=r.get('공급가액',np.nan)/q if q>0 and not r.get('원가검토',False) else np.nan
            elif kind=='transfer':
                wh=r.get('출고창고명','');dest=r.get('입고창고명','')
                if q<0:wh,dest=dest,wh;q=-q
                if wh==dest:continue
            elif kind=='sales':
                kind2='internal' if r.get('내부거래',False) else 'sale';g=r.get(display_field(z),np.nan);n=r.get('공급가액',np.nan)
                events.append((day,kind2,wh,dest,party,q,g,n,unit));continue
            events.append((day,kind,wh,dest,party,q,g,n,unit))
    # Intraday time unavailable. Purchases before moves, moves before sales, explicit convention.
    order={'purchase':0,'transfer':1,'sale':2,'internal':2,'self_use':3,'disposal':4}
    return sorted(events,key=lambda x:(x[0],order[x[1]]))

def build_mixed(d,cfg,partner,a,b,exclude=True):
    from .supplier_inventory import candy_codes
    a,b=pd.Timestamp(a),pd.Timestamp(b);p=d['purchase'];st=d['stock'];hq=cfg.get('hq_warehouse','본사창고(천안)')
    if p.empty or st.empty:return None
    hist=p.loc[p['거래일'].le(b)&p['수량'].gt(0)];codes=set(hist.loc[hist['거래처통합명'].eq(partner),'연결품목코드'])-{''}
    if b==DAY:
        # A counted legacy supplier can have no receipts within the available historical files.
        # The count is evidence of current presence, not evidence of historical receipt.
        codes|={c for c,v in FIXED.items() if v.get(partner,0)>0}|{c for c,v in PARTIAL.items() if v.get(partner,0)>0}|{c for c,v in ALL_HQ.items() if v==partner}
        codes &= set(d['master']['품목코드'])
    if exclude:codes-=candy_codes(d['master'])
    sets=supplier_sets(hist);shared={c for c in codes if len(sets.get(c,()))>1 or c in anchor_codes()}
    if not shared:return None
    # Scope follows the selected end-date snapshot, not future data.
    dates=sorted(st['기준일'].dropna().unique());end=max((pd.Timestamp(t) for t in dates if pd.Timestamp(t)<=b),default=None)
    start=max((pd.Timestamp(t) for t in dates if pd.Timestamp(t)<=a),default=None)
    if end is None or start is None:return {'error':'조회기간의 기초/기말 스냅샷이 없어 혼합재고 역산을 보류합니다.'}
    if end != b:return {'error':'혼합재고 추정은 기말 스냅샷 날짜와 조회 종료일이 같을 때만 제공됩니다. 종료일을 '+str(end.date())+'로 선택하세요.'}
    # Start at earliest available stock snapshot for selected date; pre-period purchases and sales are replayed.
    base=pd.Timestamp(dates[0]);stop=max(b,end);snap0=st.loc[st['기준일'].eq(base)];snap=st.loc[st['기준일'].eq(end)];op=st.loc[st['기준일'].eq(start)]
    scope=set(snap['창고명']);totals=d.get('stock_totals',pd.DataFrame());present=set(totals.loc[totals['기준일'].eq(end)&totals['합계'].notna(),'품목코드']) if not totals.empty else set(snap['품목코드']);same_scope=set(op['창고명'])==scope
    raw=d.get('erp_sales',d['sales']);frames={k:_part(raw if k=='sales' else d.get(k,p.iloc[:0]),codes,base,stop) for k in KINDS}
    # Only physical/ERP sales participate; vending synthetic quantities are not inventory movements.
    rows=[];checks=[];corrections=[];details=[]
    for code in sorted(codes):
        initial=snap0.loc[snap0['품목코드'].eq(code)].groupby('창고명')['재고수량'].sum().to_dict()
        erp=snap.loc[snap['품목코드'].eq(code)].groupby('창고명')['재고수량'].sum().to_dict();erp_hq=erp.get(hq,0.) if hq in scope and (code in present or hq in erp) else np.nan
        events=_events_for(code,frames,hq)
        # Use anchor only when report end equals the measured snapshot. No future leakage.
        anchor=end==DAY and b==DAY and hq in scope and code in anchor_codes()
        target,status=physical_targets(code,erp_hq,{}) if anchor else ({},'미실사')
        result=_simulate(events,initial,hq,a,b);best=result
        # Calibrate outgoing mix to endpoint, not by inventing extra sales. Only exact count anchors.
        if target:
            constrained=(set(target)-{UNKNOWN}) if code in PARTIAL else (set(target)|set(result[0][hq]))
            weights={k:1. for k in set(target)|set(result[0][hq])};score=lambda z:sum(abs(z[0][hq].get(k,0)-target.get(k,0)) for k in constrained)
            bestscore=score(best)
            for _ in range(5):
                for k in weights:
                    if k not in constrained:continue
                    predicted=result[0][hq].get(k,0);desired=target.get(k,0)
                    weights[k]=float(np.clip(weights[k]*((predicted+10)/(desired+10))**.55,.02,50))
                result=_simulate(events,initial,hq,a,b,weights);sc=score(result)
                if sc<bestscore:best,bestscore=result,sc
        bal,sold,gross,net,cost,cost_q,moves,missing_amt,shortage,neg=best
        # Endpoint corrections are shown separately. Never silently convert an adjustment to sales.
        simulated_hq=dict(bal[hq]);adj={}
        if target:
            adj={k:target.get(k,0)-simulated_hq.get(k,0) for k in set(target)|set(simulated_hq)};bal[hq]=defaultdict(float,target)
            for k,v in adj.items():
                if abs(v)>1e-7:corrections.append({'품목코드':code,'거래처':k,'보정 전':simulated_hq.get(k,0),'기말 적용':target.get(k,0),'재고 보정':v,'근거':status})
        # Store physical attribution remains estimated; reconcile ERP totals as a separately disclosed unknown residual.
        for wh in scope:
            if wh==hq:continue
            qty=erp.get(wh,0.)
            modeled=sum(bal[wh].values());delta=qty-modeled
            if abs(delta)>1e-7:details.append({'품목코드':code,'창고':wh,'ERP':qty,'추정합계':modeled,'차이':delta})
        parties=set(sold)|set(moves)|set(bal[hq])|set(adj)|set(sets.get(code,()))|{partner}
        for wh in scope:parties.update(bal[wh])
        for k in sorted(parties):
            q=sold.get(k,0);cq=cost_q.get(k,0);g=gross.get(k,0);n=net.get(k,0)
            rows.append({'품목코드':code,'거래처':k,'판매 추정수량':q,'판매 추정금액':g if not missing_amt.get(k,0) else np.nan,'순매출 추정':n if not missing_amt.get(k,0) else np.nan,'추정 판매원가':cost.get(k,0) if q>=0 and abs(cq-q)<1e-6 else np.nan,'원가 적용수량':cq,'본사 순이동 추정':moves.get(k,0),'본사 기말':bal[hq].get(k,0),'매장 기말 추정':sum(bal[w].get(k,0) for w in scope if w!=hq),'본사 보정':adj.get(k,0),'본사 근거':status})
        fs={k:_part(v,{code},a,b) for k,v in frames.items()};all_sales=fs['sales'];all_ext=all_sales.loc[~all_sales['내부거래']] if not all_sales.empty else all_sales;s=all_sales.loc[all_sales['창고명'].isin(scope)] if not all_sales.empty else all_sales;external=s.loc[~s['내부거래']] if not s.empty else s;internal=s.loc[s['내부거래']] if not s.empty else s
        t=fs['transfer'];cross=0.
        if not t.empty:cross=_sum(t.loc[t['입고창고명'].isin(scope)&~t['출고창고명'].isin(scope)],'수량')-_sum(t.loc[t['출고창고명'].isin(scope)&~t['입고창고명'].isin(scope)],'수량')
        opening=_sum(op.loc[op['품목코드'].eq(code)&op['창고명'].isin(scope)],'재고수량');pall=_sum(fs['purchase'],'수량');own=_sum(fs['purchase'].loc[fs['purchase']['거래처통합명'].eq(partner)],'수량');sell=_sum(external,'수량');intq=_sum(internal,'수량');selfq=_sum(fs['self_use'].loc[fs['self_use']['창고명'].isin(scope)] if not fs['self_use'].empty else fs['self_use'],'수량');dispose=_sum(fs['disposal'],'수량');erpall=sum(erp.values());calc=opening+pall-sell-intq-selfq-dispose+cross
        checks.append({'품목코드':code,'기초 ERP':opening,'선택업체 매입':own,'타업체 매입':pall-own,'전체 매입':pall,'선택업체 매입금액':_sum(fs['purchase'].loc[fs['purchase']['거래처통합명'].eq(partner)],'공급가액'),'전체 매입금액':_sum(fs['purchase'],'공급가액'),'외부 판매금액':_sum(external,display_field(external)),'외부 판매':sell,'전창고 외부 판매':_sum(all_ext,'수량'),'범위밖 외부 판매':_sum(all_ext,'수량')-sell,'내부 판매':intq,'자가사용':selfq,'폐기(창고 미확인)':dispose,'범위외 순이동':cross,'계산 기말':calc,'ERP 기말':erpall,'ERP 차이':erpall-calc,'본사 실사/참고 기말':sum(target.values()) if target else np.nan,'본사 ERP':erp_hq,'본사 실사 보정':sum(target.values())-erp_hq if target else np.nan,'추정 부족 누계':shortage,'음수 기초':neg,'실사 근거':status})
    # Report only a snapshot-aligned reconciliation; period estimate can still be viewed with warnings.
    complete=all(k not in d['blocked'] and coverage(d['manifest'],v,base,stop) for k,v in KINDS.items())
    from .analytics import monthly
    pp=_part(frames['purchase'],codes,a,b);ss=_part(frames['sales'],codes,a,b);ss=ss.loc[~ss['내부거래']&ss['창고명'].isin(scope)] if not ss.empty else ss
    monthly_rows=[]
    for k,frame,label,kind in [('purchase',pp,'매입','매입현황'),('sales',ss,'판매','판매현황')]:
        for field,unit in [('수량','수량'),('공급가액' if k=='purchase' else display_field(frame),'금액')]:
            f=monthly(frame,d['manifest'],kind,a,b,field,blocked=k in d['blocked']).rename(columns={'금액':'값'});f['구분']=label;f['단위']=unit;monthly_rows.append(f)
    return dict(monthly=pd.concat(monthly_rows,ignore_index=True),rows=pd.DataFrame(rows),checks=pd.DataFrame(checks),corrections=pd.DataFrame(corrections),store_gaps=pd.DataFrame(details),shared=len(shared),codes=len(codes),base=base,start=start,end=end,aligned=start==a and end==b and same_scope,complete=complete,partner=partner,anchor_day=DAY,pending=PENDING)
