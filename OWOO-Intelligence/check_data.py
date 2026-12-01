import argparse
from pathlib import Path
from core.loader import ROOT,settings,FOLDERS
from core.engine import prepare
p=argparse.ArgumentParser();p.add_argument('--data',default=str(ROOT/'data'));args=p.parse_args()
d=prepare(Path(args.data),settings());print('자료별 행수:');print({FOLDERS[k]:len(d[k]) for k in FOLDERS});print(d['manifest'].to_string(index=False));print(d['issues'].to_string(index=False));
for k in ('purchase','sales'):
    if not d[k].empty:print(d[k].groupby('거래유형')[['수량','공급가액']].sum().to_string())
