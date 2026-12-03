"""V2.0 reporting policy. ERP sources stay untouched; synthetic sales are a proxy.
VAT-inclusive display is separate from accounting supply value. Explicit SKU
aliases only for known one-to-one vending products; no guessed pack conversion.
"""
import numpy as np
import pandas as pd
from .loader import clean, namekey, partnerkey, issue
from .analytics import coverage

# Common purchase code -> destination-specific selling code, one-to-one units.
KIMHAE = dict(zip(['001','002','005','009','004','003','008','012','013'],
                  ['100','101','102','103','104','105','107','108','109']))
KIMHAE = {'MAPAA'+a+'ZZZ000':'MAPAA'+b+'ZZZ000' for a,b in KIMHAE.items()}
# Only Gimhae Lotte uses non-ERP vending. No fuzzy substring matches.
KIMHAE_WAREHOUSES = {partnerkey(x) for x in ('김해롯데','김해 롯데워터파크','김해롯데워터파크','롯데워터파크(김해)')}
KIMHAE_SPECIAL = set(KIMHAE.values()) | {'MAPAA106ZZZ000'}

def kimhae_warehouse(v):
    return partnerkey(v) in KIMHAE_WAREHOUSES

def vending_codes(master):
    if master.empty or '소분류' not in master:return set()
    return set(master.loc[master['소분류'].map(namekey).eq('자판기'),'품목코드'].map(clean))-{''}

def gross_sales(frame):
    """Exact ERP total; only fall back to net + recorded VAT, never multiply ERP net."""
    net=pd.to_numeric(frame.get('공급가액',pd.Series(np.nan,index=frame.index)),errors='coerce')
    tax=pd.to_numeric(frame.get('부가세',pd.Series(np.nan,index=frame.index)),errors='coerce')
    gross=pd.to_numeric(frame.get('합계',pd.Series(np.nan,index=frame.index)),errors='coerce')
    return gross.where(gross.notna(),net+tax)

def display_sales(frame):
    """Compatibility adapter: legacy report output key 공급가액 means display revenue
    only within store/swimwear report copies; raw frame remains net accounting data."""
    if '판매표시금액' not in frame:return frame
    out=frame.copy();out['공급가액']=out['판매표시금액'];return out

def display_field(frame):return '판매표시금액' if '판매표시금액' in frame else '공급가액'

def apply_sales_policy(d,cfg,issues):
    s=d['sales'];m=d['master'];t=d['transfer'];stock=d['stock'];codes=vending_codes(m)
    if s.empty:
        # Never synthesize a complete sales report from transfer alone.
        d['vending_status']={'rows':0,'gross':np.nan,'suppressed':0,'unknown':0,'enabled':bool(codes),'coverage':False};return d
    s=s.copy();s['판매표시금액']=gross_sales(s);s['매출구분']='ERP';d['erp_sales']=s
    bad=s['판매표시금액'].isna();
    if bad.any():issue(issues,'sales','','VAT포함금액누락','합계 또는 공급가액+부가세 확인 불가 · 금액 공란 유지',int(bad.sum()))
    # Tagged transactions and manual vending totals must not be added to the proxy.
    manual=s.get('품목명',pd.Series('',index=s.index)).map(namekey).isin({'자판기매출','자판기간주매출','자판기판매','자판기판매매출'})
    tagged=s['연결품목코드'].isin(codes)|s.get('소분류',pd.Series('',index=s.index)).map(namekey).eq('자판기')
    kimhae=s.get('창고명',pd.Series('',index=s.index)).map(kimhae_warehouse)
    suppress=(manual|tagged)&kimhae&~s['내부거래']&bool(codes);suppressed=int(suppress.sum());d['vending_suppressed']=s.loc[suppress].copy();s=s.loc[~suppress].copy()
    if suppressed:issue(issues,'sales','','자판기중복방지','김해롯데 자판기 관련 ERP/수기 매출만 제외 · 창고이동 간주매출로 대체(원본 보존)',suppressed)
    if not codes:
        d['sales']=s;d['vending_status']={'rows':0,'gross':np.nan,'suppressed':suppressed,'unknown':0,'enabled':False,'coverage':False};return d
    hq=partnerkey(cfg.get('hq_warehouse','본사창고(천안)'))
    # Scope is explicitly confirmed by the user; other retail movements are never sales.
    # Historical Gimhae movements need not appear in the most recent stock snapshot.
    stores=KIMHAE_WAREHOUSES-{hq}
    uni=m.loc[~m['품목코드'].duplicated(False)].set_index('품목코드')
    byname={partnerkey(v):v for v in stock.get('창고명',[]) if clean(v)}
    # Keep canonical labels consistent with recorded sales aliases where possible.
    for v in s['창고명'].dropna().unique() if '창고명' in s else []:byname[partnerkey(v)]=v
    reverse={b:a for a,b in KIMHAE.items()};reverse['MAPAA008ZZZ']='MAPAA008ZZZ000'
    # Do not extend the reporting horizon past the ERP sales query end.
    spans=d['manifest'].loc[d['manifest']['자료'].eq('판매현황')&d['manifest']['상태'].eq('읽음'),'조회종료']
    sales_end=pd.to_datetime(spans,errors='coerce').max()
    if pd.isna(sales_end):sales_end=d['erp_sales']['거래일'].max()
    purchased=set(d['purchase'].loc[d['purchase']['수량'].gt(0),'연결품목코드']) if not d['purchase'].empty else set()
    records=[];unknown=0;out_of_scope=0
    if 'transfer' not in d['blocked'] and not t.empty:
        for r in t.loc[t['연결품목코드'].isin(codes)&t['거래일'].le(sales_end)].to_dict('records'):
            f,to=partnerkey(r['출고창고명']),partnerkey(r['입고창고명'])
            if f==hq and to in stores:dest=to;sign=1
            elif to==hq and f in stores:dest=f;sign=-1
            else:
                continue  # Other-store movement is normal inventory movement.
            code=r['연결품목코드'];q=r['수량']*sign
            canonical=reverse.get(code,code)
            # Require an explicit Gimhae price SKU; never assume another store's price.
            price_code=code if code in KIMHAE_SPECIAL else KIMHAE.get(canonical,'')
            price=uni.loc[price_code,'출고단가'] if price_code in codes and price_code in uni.index and '출고단가' in uni else np.nan
            if pd.isna(price) or price<=0:price=np.nan
            gross=q*price if pd.notna(q) else np.nan
            if pd.isna(gross):unknown+=1
            # Use one-to-one common item for supplier matching, not a fabricated ERP SKU sale.
            if canonical not in codes or canonical not in uni.index or (code!=canonical and code in purchased):canonical=code
            if canonical not in uni.index:
                unknown+=1
                continue
            item=uni.loc[canonical]
            net=round(gross/1.1) if pd.notna(gross) else np.nan  # standard VAT proxy, not an ERP tax record
            row={'거래일':r['거래일'],'일자-No.':r.get('일자-No.',''),'원본파일':r.get('원본파일',''),'원본행':r.get('원본행',np.nan),'시트':r.get('시트',''),'품목코드':canonical,'연결품목코드':canonical,'연결상태':'자판기 이동 매핑','연결후보수':1,'품목명':item['품목명'],'바코드':item.get('바코드',''),'모델번호':item.get('모델번호',''),'COLOR':item.get('COLOR',''),'SIZE':item.get('SIZE',''),'대분류':item.get('대분류',''),'소분류':'자판기','창고명':byname.get(dest,r['입고창고명'] if sign==1 else r['출고창고명']),'거래처명':'자판기 간주매출','거래처통합명':'자판기 간주매출','내부거래':False,'거래유형':'자판기 간주매출','수량':q,'단가':price,'실제단가':net/q if pd.notna(q) and q!=0 else np.nan,'공급가액':net,'부가세':gross-net,'합계':gross,'판매표시금액':gross,'매출구분':'자판기 간주매출','이동품목코드':code,'가격품목코드':price_code}
            records.append(row)
    proxy=pd.DataFrame(records)
    if len(proxy):s=pd.concat([s,proxy],ignore_index=True,sort=False)
    else:s=s.reset_index(drop=True)
    if unknown:issue(issues,'sales','','자판기단가미확정','출고단가/판매단위 미확정 이동 · 수량 유지, 금액 공란',unknown)
    valid_period=False
    if not d['erp_sales'].empty:
        a,b=d['erp_sales']['거래일'].min(),sales_end;valid_period='transfer' not in d['blocked'] and coverage(d['manifest'],'창고이동',a,b)
    if not valid_period:issue(issues,'sales','','자판기이동기간','창고이동 자료의 판매기간 전체 조회 미확인 · 간주매출 잠정')
    d['sales']=s;d['vending_sales']=proxy
    d['vending_status']={'rows':len(proxy),'gross':proxy['판매표시금액'].sum(min_count=1) if len(proxy) else np.nan,'suppressed':suppressed,'unknown':unknown,'enabled':True,'coverage':valid_period,'outside':out_of_scope,'suppressed_gross':d['vending_suppressed']['판매표시금액'].sum(min_count=1),'manual_rows':int((manual&suppress).sum()),'tagged_rows':int((tagged&suppress).sum())}
    return d

# User-supplied monthly cash/actual vending revenue (VAT included).
KIMHAE_ACTUAL_2026={1:482000,2:270500,3:40500,4:23000,5:283000,6:610500,7:2766500,8:3334500,9:209000,10:64000,11:40000}
MANUAL_VENDING_NAMES={namekey(x) for x in ('김해 자판기','자판기 매출','김해 자판기 매출','자판기 간주매출','자판기 판매','자판기 판매매출')}

def actual_retail_sales(d):
    """Retail report: actual ERP sales + known missing monthly Gimhae total.
    Preserve normal tagged ERP sales; only identical manual aggregate rows are replaced.
    Transfer proxy remains separate in d['sales'] for supplier analyses.
    """
    if 'erp_sales' not in d:return d['sales']
    s=d['erp_sales'].copy()
    if s.empty:return s
    dates=pd.to_datetime(s['거래일'],errors='coerce');known=dates.dt.year.eq(2026)&dates.dt.month.isin(KIMHAE_ACTUAL_2026)
    mf=d['manifest']
    eligible={month for month in KIMHAE_ACTUAL_2026 if 'sales' not in d['blocked'] and coverage(mf,'판매현황',pd.Timestamp(2026,month,1),pd.Timestamp(2026,month,1)+pd.offsets.MonthEnd(0))}
    name=s.get('품목명',pd.Series('',index=s.index)).map(namekey)
    same=known&dates.dt.month.isin(eligible)&s['창고명'].map(kimhae_warehouse)&name.isin(MANUAL_VENDING_NAMES)&~s['내부거래']
    s=s.loc[~same].copy();records=[]
    for month,gross in KIMHAE_ACTUAL_2026.items():
        start=pd.Timestamp(2026,month,1);day=start+pd.offsets.MonthEnd(0)
        if month not in eligible:continue
        net=round(gross/1.1)
        records.append({'거래일':day,'창고명':'김해롯데','품목명':'김해 자판기','품목코드':'','연결품목코드':'','모델번호':'김해 자판기','대분류':'자판기','소분류':'자판기','SIZE':'','거래처명':'김해 자판기','거래처통합명':'김해 자판기','내부거래':False,'매출구분':'자판기 확정매출','수량':0.,'단가':np.nan,'공급가액':net,'부가세':gross-net,'합계':gross,'판매표시금액':gross})
    return pd.concat([s,pd.DataFrame(records)],ignore_index=True,sort=False) if records else s.reset_index(drop=True)
