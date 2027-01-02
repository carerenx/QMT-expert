from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,time
import pandas as pd
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_sina_20270102';raw=O/'raw';T=pd.read_csv(R/'data/frozen_targets.csv');T=T[T.cohort=='late_5m'];assert len(T)==8;cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)};rows=[]
for z in T.itertuples():
 for c in z.picks.split():rows.append(dict(date=z.date,group=z.group,code=c,symbol=('sz.' if c.startswith('00') else 'sh.')+c,mode=z.mode,last=cal[min(di[z.date]+z.hold+5,len(cal)-1)],hold=z.hold))
W=pd.DataFrame(rows);W.to_csv(O/'frozen_windows.csv',index=False);requests=[(c,5) for c in sorted(W[W.date=='2026-11-19'].symbol.unique())]+[(c,15) for c in sorted(W.symbol.unique())]
(O/'protocol.json').write_text(json.dumps(dict(scope='Eight previously frozen late groups, no post-outcome substitution. Public Sina verified ordinary endpoint last1970 actual bars; 5m true coverage only latest Nov19, 15m for all four dates (NOT equivalent), 1.5s spacing after success, stop first denial/error. TDX independent actual daily, issuer reference and exact prior frozen price; 5m signal price+volume, 15m signal close only because length differs. Actual ST future source unavailable cloud, distinguish conditional quote simulation from historical accepted actual ST audit.',requests=requests),indent=2));man=[]
try:
 for c,s in requests:
  u='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol=c.replace('.',''),scale=s,ma='no',datalen=1970));p=raw/f'{c}_{s}.json'
  if not p.exists():
   with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=35) as r:b=r.read()
   p.write_bytes(b);time.sleep(1.5)
  b=p.read_bytes();q=pd.DataFrame(json.loads(b));assert {'day','open','high','low','close','volume','amount'}.issubset(q.columns) and len(q)<=1970 and q.day.is_unique;man.append(dict(symbol=c,scale=s,rows=len(q),first=q.day.min(),last=q.day.max(),sha=hashlib.sha256(b).hexdigest(),url=u));(O/'source_manifest.json').write_text(json.dumps(man,indent=2));print(c,s,len(q),q.day.min(),flush=True)
except Exception as e:(O/'source_failure.json').write_text(json.dumps({'error':repr(e),'note':'stopped immediately, no retry'},indent=2));raise
(O/'result.json').write_text(json.dumps(dict(requested=len(requests),files=len(man),rows=sum(x['rows'] for x in man)),indent=2))
