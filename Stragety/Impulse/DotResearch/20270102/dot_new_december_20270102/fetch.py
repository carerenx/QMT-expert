from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,time,threading,concurrent.futures
import pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_new_december_20270102';B=R/'dot_late_daily_probe_20270102';D=O/'raw_tx';D.mkdir(exist_ok=True)
C=sorted(pd.read_csv(O/'plans.csv').instrument.unique());assert len(C)<=300;stop=threading.Event()
def get(c):
 sym=c.replace('.','');p=D/(sym+'.json')
 if stop.is_set():return dict(code=c,error='rate-restricted')
 try:
  pilot=B/(sym+'_tx.json')
  if p.exists():b=p.read_bytes()
  elif pilot.exists():b=pilot.read_bytes()
  else:
   u='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?'+urllib.parse.urlencode({'_var':'kline_day','param':f'{sym},day,2026-10-01,2026-12-31,100,'})
   with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://gu.qq.com/'}),timeout=30) as r:b=r.read()
   time.sleep(1)
  t=b.decode('utf8');x=json.loads(t[t.index('{'):].rstrip(';\\r\\n '));z=x['data'][sym]['day'];assert len(z)>5
  if not p.exists():p.write_bytes(b)
  return dict(code=c,rows=len(z),first=z[0][0],last=z[-1][0],sha256=hashlib.sha256(b).hexdigest())
 except Exception as e:
  if getattr(e,'code',None) in [403,429]:stop.set()
  return dict(code=c,error=str(e))
out=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
 for i,x in enumerate(pool.map(get,C)):
  out.append(x)
  if (i+1)%25==0:print('requests',i+1,'/',len(C),'success',sum('rows' in z for z in out),flush=True)
(O/'fetch_manifest.json').write_text(json.dumps(out,indent=2),encoding='utf8');print('complete',len(out),sum('rows' in z for z in out),flush=True)
