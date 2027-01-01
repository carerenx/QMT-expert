from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,pandas as pd,time
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_sina_1m_probe_20270102');out=[]
for c in ['sh510300','sh600519','sz131810']:
 url='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol=c,scale=1,ma='no',datalen=1970))
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=20) as r:b=r.read()
  p=O/(c+'.json');p.write_bytes(b);v=json.loads(b);n=len(v) if isinstance(v,list) else 0;x=dict(code=c,status=n,first=v[0].get('day') if n else None,last=v[-1].get('day') if n else None,sha256=hashlib.sha256(b).hexdigest(),url=url);print(x,flush=True);out.append(x)
 except Exception as e:print(c,type(e).__name__,str(e),flush=True);out.append(dict(code=c,error=str(e)))
 time.sleep(1.4)
(O/'result.json').write_text(json.dumps(out,indent=2))
