from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,time,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sina_15m_source_20270102';O.mkdir(exist_ok=True);RAW=O/'raw';RAW.mkdir(exist_ok=True)
# Fixed codes known available in archive, mixed exchanges and sectors. No performance selection.
codes=['sh510300','sh600519','sz000001','sh600000','sz000858','sh600036','sz000333','sz002415']
def fetch(c):
 p=RAW/(c+'.json')
 url='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol=c,scale=15,ma='no',datalen=1970))
 if p.exists():z=json.loads(p.read_text());b=z['body'].encode();assert z['sha256']==hashlib.sha256(b).hexdigest()
 else:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=40) as r:b=r.read()
  z=dict(code=c,url=url,sha256=hashlib.sha256(b).hexdigest(),body=b.decode('utf8'));p.write_text(json.dumps(z),encoding='utf8');time.sleep(1.4)
 q=pd.DataFrame(json.loads(b));assert {'day','open','high','low','close','volume'}.issubset(q.columns)
 return q,z
if __name__=='__main__':
 a=[]
 for c in codes:
  try:
   q,z=fetch(c);a.append(dict(code=c,rows=len(q),first=q.day.min(),last=q.day.max(),sha256=z['sha256'],url=z['url']));print(a[-1],flush=True)
  except Exception as e:print(c,type(e).__name__,str(e),flush=True)
 (O/'source_manifest.json').write_text(json.dumps(a,indent=2))
