from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,urllib.request,urllib.parse,time
O=Path('research/dot_sector_etf_continuous_allocation_20270102');raw=O/'raw';raw.mkdir(exist_ok=True);end='2026-12-31';all0={};man=[]
for i in range(3):
 url='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?'+urllib.parse.urlencode({'_var':'kline_day','param':f'sh510300,day,,{end},640,','r':'0.751892490072597'})
 p=raw/f'510300_{i}.json'
 if not p.exists():
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://gu.qq.com/'}),timeout=25) as f:b=f.read()
  p.write_bytes(b);time.sleep(1.5)
 b=p.read_bytes();s=b.decode();a=json.loads(s[s.index('{'):].rstrip(';\r\n '))['data']['sh510300']['day'];assert len(a)<=640 and a[-1][0]<=end;all0.update({x[0]:x for x in a});man.append(dict(url=url,sha=hashlib.sha256(b).hexdigest(),rows=len(a),first=a[0][0],last=a[-1][0]));end=(pd.Timestamp(a[0][0])-pd.Timedelta(days=1)).strftime('%Y-%m-%d')
N=pd.read_csv('data/nav_daily.csv',dtype={'code':str});N=N[N.code=='510300'].sort_values('date');rows=[]
for z in N.itertuples():
 a=all0[z.date];op,cl,h,l,v=map(float,a[1:6]);am=float(a[8])*1e4;assert abs(cl-z.raw_close)<1e-6,(z.date,cl,z.raw_close);oldop=z.raw_close*z.market_adj_open/z.market_adj;assert abs(op-oldop)<1e-6,(z.date,op,oldop);assert l<=op<=h and l<=cl<=h and l*.99<=am/(v*100)<=h*1.01
 rows.append(dict(code='510300',date=z.date,open=op,close=cl,high=h,low=l,volume_lot=v,amount=am,signal_index=z.market_adj,split=z.market_split,cash=z.cash))
pd.DataFrame(rows).to_csv(O/'benchmark_daily.csv',index=False);(O/'benchmark_source_manifest.json').write_text(json.dumps(man,indent=2));print('exact benchmark',len(rows),flush=True)
