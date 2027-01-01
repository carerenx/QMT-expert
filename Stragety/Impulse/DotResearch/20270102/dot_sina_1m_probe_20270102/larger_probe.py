from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,time
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_sina_1m_probe_20270102');url='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol='sh510300',scale=1,ma='no',datalen=10000))
try:
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=30) as r:b=r.read()
 q=json.loads(b);n=len(q) if isinstance(q,list) else 0;res=dict(rows=n,first=q[0].get('day') if n else None,last=q[-1].get('day') if n else None,sha256=hashlib.sha256(b).hexdigest(),url=url);(O/'sh510300_extended.json').write_bytes(b);print(res,flush=True)
except Exception as e:res=dict(error=str(e));print(res,flush=True)
(O/'extended_result.json').write_text(json.dumps(res,indent=2))
