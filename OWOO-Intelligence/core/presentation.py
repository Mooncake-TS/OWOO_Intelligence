"""Small pure helpers for navigation and safer exports."""
import io
import pandas as pd

NAVIGATION={
    '실적 분석':['종합현황','거래처별 분석','상품별 분석','매장별 분석'],
    '재고 관리':['재고 건전성','매입 후 판매율','창고이동 분석','재고수불 검증'],
    '구매 전략':['부족상품·긴급발주','재고 재배치','매입 적절성 검토'],
    '사업계획':['AI 매출예측·사업계획'],
    '시스템 관리':['데이터 품질','설정 및 개발계획'],
}

def safe_export(frame):
    x=frame.copy()
    def escaped(v):
        if isinstance(v,str) and (v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n'))):return "'"+v
        return v
    for c in x.select_dtypes(include=['object','string']).columns:
        x[c]=x[c].map(escaped)
    return x

def export_bytes(frame,fmt):
    x=safe_export(frame)
    if fmt=='csv':return x.to_csv(index=False).encode('utf-8-sig')
    if fmt!='xlsx':raise ValueError('지원하지 않는 형식')
    if len(x)>1_048_575:raise ValueError('엑셀 행 제한 초과: CSV를 선택하세요.')
    # Write-only avoids retaining a full workbook of cell objects in memory.
    from openpyxl import Workbook
    import numpy as np
    wb=Workbook(write_only=True);ws=wb.create_sheet('분석결과');ws.append([str(c) for c in x.columns])
    for row in x.itertuples(index=False,name=None):
        ws.append([None if pd.isna(v) else v.item() if isinstance(v,np.generic) else v.to_pydatetime() if isinstance(v,pd.Timestamp) else str(v) if isinstance(v,pd.Period) else v for v in row])
    buf=io.BytesIO();wb.save(buf);return buf.getvalue()

