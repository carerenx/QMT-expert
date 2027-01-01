from pathlib import Path
import urllib.request,json,re,concurrent.futures
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_cross_asset_20270102')
def fetch(c):
 u='https://fund.eastmoney.com/pingzhongdata/'+c+'.js'
 try:
  req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://fund.eastmoney.com/'})
  with urllib.request.urlopen(req,timeout=20) as r:b=r.read()
  t=b.decode('utf8',errors='replace');m=re.search(r'var\s+Data_netWorthTrend\s*=\s*(\[.*?\]);',t,re.S);assert m
  a=json.loads(m.group(1));(O/(c+'_nav.json')).write_text(json.dumps(a,ensure_ascii=False),encoding='utf8')
  return dict(code=c,url=u,n=len(a),last=a[-1],sha=__import__('hashlib').sha256(b).hexdigest())
 except Exception as e:return dict(code=c,url=u,error=str(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:out=list(ex.map(fetch,['511010','511260','518880','159934']))
(O/'nav_sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8');print(out,flush=True)
