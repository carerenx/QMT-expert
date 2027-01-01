from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,time,pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_minute_source_20270102';a=[]
for c in ['sh204001','sz131810']:
 for scale in [5,15]:
  url='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol=c,scale=scale,ma='no',datalen=1970));p=O/f'{c}_{scale}.json'
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=40) as r:b=r.read()
   q=pd.DataFrame(json.loads(b));assert {'day','open','high','low','close','volume'}.issubset(q.columns);p.write_bytes(b);a.append(dict(code=c,scale=scale,rows=len(q),first=q.day.min(),last=q.day.max(),sha256=hashlib.sha256(b).hexdigest(),url=url));print(a[-1],flush=True)
  except Exception as e:print(c,scale,type(e).__name__,str(e),flush=True)
  time.sleep(1.4)
(O/'source_manifest.json').write_text(json.dumps(a,indent=2))
