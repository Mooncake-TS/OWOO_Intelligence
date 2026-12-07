"""Map the shared ERP tables onto the existing THEME reporting schema."""
import pandas as pd
from .sales_policy import actual_retail_sales


def adapt_frame(x, sales=False):
    x=x.copy()
    if x.empty: raise ValueError('공통 판매/매입 자료가 없거나 기간 중복으로 차단되었습니다.')
    def col(k,default=''):
        return x[k] if k in x else pd.Series(default,index=x.index)
    def txt(k):return col(k).fillna('').astype(str)
    code=txt('연결품목코드'); category=txt('대분류'); sub=txt('소분류')
    tagok=category.ne(''); category=category.where(tagok,'미분류'); sub=sub.where(sub.ne(''),category)
    customer=txt('거래처명'); warehouse=txt('창고명')
    frame=pd.DataFrame({'거래구분':'매출' if sales else '매입','거래번호':txt('일자-No.'),'거래일자':col('거래일'),
        '태그':category+' > '+sub,'유형':category,'소분류':sub,'표준SKU':code.where(code.ne(''),'미연결:'+txt('바코드')+':'+txt('품목명')),
        '모델번호':txt('모델번호'),'COLOR':txt('COLOR'),'SIZE':txt('SIZE'),'품목명':txt('품목명'),
        '거래처명':customer.where(customer.ne(''),warehouse),'판매처명_원본':customer,'창고명':warehouse,
        'SKU연결상태':code.ne(''),'태그연결상태':tagok,'원본파일':txt('원본파일'),'매출구분':txt('매출구분')})
    for k in ['수량','단가','공급가액','부가세','합계']:
        frame[k]=pd.to_numeric(col(k,float('nan')),errors='coerce')
    frame['금액공란']=frame[['단가','공급가액','부가세','합계']].isna().any(axis=1)
    frame['연도']=frame['거래일자'].dt.year.astype('Int64');frame['월']=frame['거래일자'].dt.month.astype('Int64');frame['연월']=frame['거래일자'].dt.strftime('%Y-%m')
    return frame


def report(f):
    n=len(f); connected=int(f['SKU연결상태'].sum()); tagged=int(f['태그연결상태'].sum())
    return dict(rows=n,invalid_dates=int(f['거래일자'].isna().sum()),missing_amount_rows=int(f['금액공란'].sum()),negative_quantity_rows=int(f['수량'].lt(0).sum()),exact_duplicate_rows=int(f.duplicated(keep=False).sum()),category_blank_rows=int(f['유형'].eq('').sum()),original_customer_blank_rows=int(f['판매처명_원본'].eq('').sum()),display_customer_blank_rows=int(f['거래처명'].eq('').sum()),sku_matched_rows=connected,sku_unmatched_rows=n-connected,sku_match_rate=connected/n if n else 0.,tag_matched_rows=tagged,tag_unmatched_rows=n-tagged,files=[])


def theme_data(d):
    # Keep confirmed cash sales separate from product quantities; no transfer proxy in THEME.
    s=adapt_frame(actual_retail_sales(d),True);p=adapt_frame(d['purchase'])
    q={'sales':report(s),'purchase':report(p)}
    for name,f in [('sales',s),('purchase',p)]:
        q[name+'_year_counts']={int(y):int(n) for y,n in f['연도'].value_counts().items()}
        for k,lab in [('수량','quantity'),('공급가액','supply'),('부가세','tax'),('합계','amount')]:q[name+'_total_'+lab]=float(f[k].sum())
    return s,p,q
