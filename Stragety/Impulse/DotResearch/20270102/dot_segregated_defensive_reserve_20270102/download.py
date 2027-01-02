from pathlib import Path
import json,hashlib,urllib.request,time
import pandas as pd,numpy as np
R=Path.cwd();P=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_cross_asset_20270102';O=R/'research/dot_segregated_defensive_reserve_20270102';O.mkdir(parents=True,exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True)
sources=json.loads((P/'sources.json').read_text());cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());out=[];man=[]
for x in sources:
 c=x['code'];sym=('sz' if c.startswith('15') else 'sh')+c;rows={}
 for i,y in enumerate(x['sources']):
  p=raw/f'{c}_{i}.json'
  if not p.exists():
   req=urllib.request.Request(y['url'],headers={'User-Agent':'Mozilla/5.0','Referer':'https://gu.qq.com/'})
   with urllib.request.urlopen(req,timeout=25) as f:b=f.read()
   p.write_bytes(b);time.sleep(1.5)
  b=p.read_bytes();s=b.decode();z=json.loads(s[s.index('{'):].rstrip(';\r\n '));a=z['data'][sym]['day'];assert len(a)==y['rows'] and a[0][0]==y['first'] and a[-1][0]==y['last']
  sha=hashlib.sha256(b).hexdigest();man.append(dict(code=c,page=i,rows=len(a),old_sha=y['sha256'],new_sha=sha,exact_raw=sha==y['sha256'],url=y['url']))
  for v in a:
   if v[0] in rows:assert rows[v[0]][:6]==v[:6]
   rows[v[0]]=v
 Q=[rows[d] for d in cal];assert len(Q)==1697
 for v in Q:out.append(dict(code=c,date=v[0],open=float(v[1]),close=float(v[2]),high=float(v[3]),low=float(v[4]),volume_lot=float(v[5]),amount=float(v[8])*1e4 if len(v)>8 else np.nan))
 print('defensive source',c,len(Q),sum(q['exact_raw'] for q in man if q['code']==c),flush=True)
pd.DataFrame(out).to_csv(O/'defensive_daily.csv',index=False);pd.DataFrame(man).to_csv(O/'source_manifest.csv',index=False);(O/'source_result.json').write_text(json.dumps(dict(codes=len(sources),dates=len(cal),rows=len(out),raw_pages=len(man),exact_pages=sum(v['exact_raw'] for v in man)),indent=2))

