from __future__ import annotations
import csv, re, json, io, unicodedata
from pathlib import Path
from datetime import date, datetime
import pandas as pd
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
FOLDERS={"master":"상품마스터","purchase":"매입현황","sales":"판매현황","stock":"재고현황","transfer":"창고이동","self_use":"자가사용","disposal":"폐기현황","visitors":"입장객","adjustment":"재고조정"}
REQ={"master":{"품목코드","품목명","바코드","대분류","소분류"},"purchase":{"일자-No.","품목코드","수량","공급가액","거래처명"},"sales":{"일자-No.","거래처명","창고명","수량","공급가액","바코드"},"stock":{"품목코드","바코드","합계","출고단가"},"transfer":{"일자-No.","품목코드","출고창고명","입고창고명","수량"},"self_use":{"일자-No.","바코드","창고명","수량"},"disposal":{"일자-No.","품목코드","수량"},"adjustment":{"일자-No.","품목코드","창고명","조정수량"}}
DATE_RE=re.compile(r'(?<!\d)(\d{4})[./-](\d{1,2})[./-](\d{1,2})(?!\d)')

def clean(v):
    if v is None or pd.isna(v): return ''
    if isinstance(v,float) and v.is_integer(): return str(int(v))
    return unicodedata.normalize('NFKC',str(v)).replace('\t','').strip()

def namekey(v): return re.sub(r'\s+','',clean(v)).casefold()
def partnerkey(v): return re.sub(r'[\s_]+','',clean(v)).casefold()
def header(v):
    s=clean(v)
    if s in ('품목명(규격)','품목명[규격]','품목명[규격명]','품목명(규격명)'):return '품목명'
    if s=='수량 합계':return '합계'
    return s

def as_date(v):
    if isinstance(v,(datetime,date)): return pd.Timestamp(v).normalize()
    m=DATE_RE.match(clean(v))
    if m:
        try:return pd.Timestamp(*map(int,m.groups()))
        except (ValueError,TypeError):pass
    return pd.NaT

def dates_in(s):
    out=[]
    for m in DATE_RE.finditer(clean(s)):
        try:out.append(pd.Timestamp(*map(int,m.groups())))
        except (ValueError,TypeError):pass
    return out

def filename_period(p):
    m=re.search(r'(?<!\d)(20\d{6})\s*[~～_-]\s*(20\d{6})(?!\d)',p.stem)
    if m:return tuple(pd.to_datetime(x,format='%Y%m%d',errors='coerce') for x in m.groups())
    m=re.search(r'(?<!\d)(20\d{4})(?!\d)',p.stem)
    if m:
        d=pd.to_datetime(m[1],format='%Y%m',errors='coerce')
        if pd.notna(d):return d,d+pd.offsets.MonthEnd(0)
    return pd.NaT,pd.NaT

def number(s):
    t=s.map(clean).str.replace(',','',regex=False).str.replace(' ','',regex=False)
    t=t.str.replace(r'^\((.+)\)$',r'-\1',regex=True)
    return pd.to_numeric(t.replace({'':'','-':''}),errors='coerce')

def settings(root=ROOT):
    return json.loads((Path(root)/'config/settings.json').read_text(encoding='utf-8'))

def discover(root):
    root=Path(root); result={}
    for k,f in FOLDERS.items():
        result[k]=sorted(p for p in (root/f).rglob('*') if p.is_file() and p.suffix.lower() in {'.csv','.xlsx','.xlsm'} and not p.name.startswith(('~$','.')))
    return result

def signature(root):
    return tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for group in discover(root).values() for p in group)

def read_sheets(p):
    if p.suffix.lower()=='.csv':
        raw=p.read_bytes()
        encs=['utf-16','utf-8-sig','cp949'] if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else ['utf-8-sig','cp949','utf-16']
        for enc in encs:
            try:txt=raw.decode(enc);break
            except UnicodeError:continue
        else:raise ValueError('CSV 인코딩 확인 필요')
        yield 'CSV',list(csv.reader(io.StringIO(txt))),enc
    else:
        wb=load_workbook(p,read_only=True,data_only=True)
        try:
            for s in wb:
                s.reset_dimensions() # ERP exports may declare A1:A1 incorrectly
                yield s.title,list(s.iter_rows(values_only=True)),'XLSX'
        finally:wb.close()

def issue(issues,kind,source,code,message,count=None,severity='주의'):
    issues.append(dict(자료=FOLDERS.get(kind,kind),파일=str(source),유형=code,내용=message,건수=count,상태=severity))

def parse_table(rows,k,p,sheet,issues):
    found=next((i for i,r in enumerate(rows[:25]) if REQ[k].issubset(set(map(header,r)))),None)
    if found is None:raise ValueError('필수 컬럼을 찾을 수 없음: '+', '.join(sorted(REQ[k])))
    cols=[header(x) for x in rows[found]]; pos=[i for i,x in enumerate(cols) if x]
    cols=[cols[i] for i in pos]
    if len(cols)!=len(set(cols)):raise ValueError('중복 헤더')
    df=pd.DataFrame([[clean(r[i]) if i<len(r) else '' for i in pos] for r in rows[found+1:]],columns=cols)
    df['원본행']=range(found+2,found+2+len(df));df['원본파일']=p.name;df['시트']=sheet
    title=' '.join(clean(v) for r in rows[:found] for v in r)
    if k=='adjustment':
        df['일자-No.']=df['일자-No.'].str.replace(r'^(\d{2})(?=[./-])',r'20\1',regex=True)
        df['수량']=df['조정수량']
    if k not in ('master','stock'):
        slip=df['일자-No.'].str.fullmatch(r'20\d{2}[./-]\d{1,2}[./-]\d{1,2}\s*-\s*\d+'); date_text=df['일자-No.'].where(slip,'').str.extract(r'^(20\d{2}[./-]\d{1,2}[./-]\d{1,2})',expand=False).fillna(''); df['거래일']=pd.to_datetime(date_text.map({v:as_date(v) for v in date_text.unique()})); valid=df['거래일'].notna()
        bad=~valid & df['일자-No.'].ne('') & ~df['일자-No.'].str.contains(r'합계|소계|출력|오전|오후|총계|\s계$',regex=True)
        if bad.any():issue(issues,k,p.name,'날짜해석불가','거래일 해석 불가 행 제외',int(bad.sum()))
        df=df.loc[valid].copy()
    else:
        code=df['품목코드']; df=df.loc[code.ne('') & ~code.str.contains(r'^(?:합계|총계|소계|출력)|^20\d\d[/.-]\d',regex=True)].copy()
    if k=='master':
        for c in ('모델번호','COLOR','SIZE','기존 분류'):
            if c not in df:df[c]=''
    if k!='stock':
        for c in ['수량','단가','공급가액','부가세','합계','입고단가','출고단가','금액','금액(수량*입고단가)','조정수량','장부수량','실사수량']:
            if c in df:
                n=number(df[c]);bad=n.isna() & df[c].ne('') & df[c].ne('-')
                if bad.any():issue(issues,k,p.name,'숫자해석불가',c,int(bad.sum()))
                if c in ('수량','공급가액') and n.isna().any():issue(issues,k,p.name,'필수수치누락',c,int(n.isna().sum()))
                df[c]=n
    return df,title

def stock_table(df,p,issues):
    m=re.search(r'(?<!\d)(20\d{6})(?!\d)',p.stem)
    if not m:raise ValueError('재고 파일명에 YYYYMMDD 필요')
    d=pd.to_datetime(m[1],format='%Y%m%d',errors='raise')
    cols=list(df.columns);start=cols.index('합계')+1;end=cols.index('출고단가');wh=cols[start:end]
    if not wh:raise ValueError('창고 열 없음')
    dup=df['품목코드'].duplicated(False)
    if dup.any():issue(issues,'stock',p.name,'중복품목','재고 스냅샷 품목 중복: 자동 합산하지 않음',int(dup.sum()),'오류');raise ValueError('재고 품목코드 중복')
    for c in ['합계','출고단가']+wh:
        n=number(df[c]);bad=n.isna() & df[c].ne('') & df[c].ne('-')
        if bad.any():issue(issues,'stock',p.name,'숫자해석불가',c,int(bad.sum()),'오류');raise ValueError(f'재고 수치 해석 실패: {c}')
        df[c]=n.fillna(0) if c in wh else n
    chk=df['합계'].notna() & ((df[wh].sum(axis=1)-df['합계']).abs()>1e-6)
    if chk.any():issue(issues,'stock',p.name,'창고합계차이','창고 합계와 전산 합계 불일치',int(chk.sum()))
    df['기준일']=d
    ids=['기준일','품목코드','품목명','바코드','원본파일','원본행','시트']
    # Keep the original sparse semantics (nonzero positions plus first row per warehouse),
    # without materializing the full SKU × warehouse Cartesian product.
    parts=[];idcols=[c for c in ids if c in df]
    for col in wh:
        keep=df[col].ne(0).to_numpy()
        if len(keep):keep[0]=True
        part=df.loc[keep,idcols+[col]].rename(columns={col:'재고수량'}).copy()
        part['창고명']=col;parts.append(part[idcols+['창고명','재고수량']])
    long=pd.concat(parts,ignore_index=True)
    return long,df[[c for c in ids+['합계','출고단가'] if c in df]].copy(),d

def visitor_table(rows,p,sheet):
    m=re.search(r'(20\d{2})',p.stem)
    if not m:raise ValueError('입장객 파일명 연도 필요')
    y=int(m[1]);out=[];month=None
    if not rows:return pd.DataFrame()
    for i,r in enumerate(rows[1:],2):
        if len(r)<2:continue
        mm=re.match(r'(\d{1,2})\s*월',clean(r[0]));month=int(mm[1]) if mm else month
        tag=clean(r[1]);
        if month not in range(1,13) or tag not in ('전년도','금년도'):continue
        for j,n in enumerate(rows[0][2:],2):
            n=' '.join(clean(n).split())
            if not n:continue
            v=number(pd.Series([r[j] if j<len(r) else None])).iloc[0]
            out.append({'월':pd.Timestamp(y-(tag=='전년도'),month,1),'시설명':n,'입장객수':v,'원본파일':p.name,'원본행':i,'시트':sheet})
    return pd.DataFrame(out)

def load(root,progress=None):
    groups=discover(root);total_files=sum(map(len,groups.values()));processed=0;issues=[];manifest=[];frames={k:[] for k in FOLDERS};totals=[];periods={k:[] for k in FOLDERS};stock_seen=set()
    for k,paths in groups.items():
        if not paths:issue(issues,k,'','파일누락','자료 폴더에 CSV/XLSX 없음',severity='주의' if k=='adjustment' else '오류');continue
        if k=='master' and len(paths)!=1:
            issue(issues,k,'','마스터복수','최신 상품마스터 1개만 남겨주세요',len(paths),'오류');continue
        for p in paths:
            if progress:progress(.02+.72*processed/max(1,total_files),f'{FOLDERS[k]} 읽기 · {processed+1}/{total_files} 파일')
            processed+=1
            per=[];tt=[];meta=[]
            try:
                for sheet,rows,enc in read_sheets(p):
                    if not rows:continue
                    if k=='visitors':
                        df=visitor_table(rows,p,sheet)
                        if not df.empty:per.append(df);meta.append((sheet,enc,len(df),pd.NaT,pd.NaT,'',''))
                        continue
                    try:df,title=parse_table(rows,k,p,sheet,issues)
                    except ValueError:
                        if len(rows)<=2:continue
                        raise
                    if k=='stock':
                        df,total,d=stock_table(df,p,issues);tt.append(total);lo=hi=d;start=end=d
                        td=dates_in(title)
                        if td and td[0]!=d:raise ValueError('재고 파일명과 내부 기준일 불일치')
                    elif k=='master':lo=hi=start=end=pd.NaT
                    else:
                        lo=df['거래일'].min();hi=df['거래일'].max();td=dates_in(title);fs,fe=filename_period(p)
                        start,end=(td[0],td[1]) if len(td)>=2 else (fs,fe)
                        if pd.notna(fs) and pd.notna(start) and (fs!=start or fe!=end):issue(issues,k,p.name,'기간불일치',f'파일명 {fs.date()}~{fe.date()} / 내부 {start.date()}~{end.date()}')
                        if pd.notna(start) and pd.notna(lo) and (lo<start or hi>end):
                            issue(issues,k,p.name,'조회기간밖거래','실제 거래일이 조회기간 밖에 있음. 전체 자료 보존, 검토 필요')
                            start=min(start,lo);end=max(end,hi)
                        if pd.isna(start):start,end=lo,hi;issue(issues,k,p.name,'조회기간미확정','실제 거래일만 확인 가능')
                    meta.append((sheet,enc,len(df),lo,hi,start,end));per.append(df)
                if not per:raise ValueError('유효한 데이터 시트 없음')
                if k=='stock':
                    ds={m[3] for m in meta}
                    if stock_seen & ds or len(ds)!=len(meta):raise ValueError('동일 기준일 재고 파일 중복')
                    stock_seen.update(ds)
                if k not in ('master','stock','visitors'):
                    for _,_,_,_,_,a,b in meta:
                        if pd.notna(a) and pd.notna(b):periods[k].append((a,b,p.name))
                frames[k].extend(per);totals.extend(tt)
                for sheet,enc,n,lo,hi,a,b in meta:manifest.append(dict(자료=FOLDERS[k],파일=p.name,시트=sheet,형식=enc,행수=n,최초거래일=lo,최종거래일=hi,조회시작=a,조회종료=b,상태='읽음'))
            except Exception as e:
                issue(issues,k,p.name,'읽기실패',str(e),severity='오류');manifest.append(dict(자료=FOLDERS[k],파일=p.name,상태='오류'))
    if progress:progress(.75,'조회기간 및 파일 중복 확인')
    blocked=set()
    for k,ps in periods.items():
        ps.sort(key=lambda x:x[0]);last=None
        for a,b,n in ps:
            if last is not None and a<=last[1]:
                issue(issues,k,n,'기간중복',f'{last[2]}와 조회기간 중복. 해당 자료 유형 전체 집계 중단',severity='오류');blocked.add(k)
            if last is None or b>last[1]:last=(a,b,n)
        if k in ('purchase','sales') and ps:
            expected=set(pd.period_range(min(x[0] for x in ps),max(x[1] for x in ps),freq='M'))
            covered=set().union(*(set(pd.period_range(a,b,freq='M')) for a,b,_ in ps))
            missing=sorted(expected-covered)
            if missing:issue(issues,k,'','월누락',', '.join(map(str,missing)),len(missing))
    data={k:pd.concat(v,ignore_index=True) if v else pd.DataFrame() for k,v in frames.items()}
    for k in blocked:data[k]=pd.DataFrame()
    data['stock_totals']=pd.concat(totals,ignore_index=True) if totals else pd.DataFrame()
    data['manifest']=pd.DataFrame(manifest,columns=['자료','파일','시트','형식','행수','최초거래일','최종거래일','조회시작','조회종료','상태']);data['issues']=issues;data['blocked']=blocked
    return data
