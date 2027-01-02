from pathlib import Path
import urllib.request,urllib.parse,urllib.error,re,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_nav_share_source_20270102';O.mkdir(exist_ok=True)
urls={'sse_page':'https://www.sse.com.cn/market/funddata/volumn/etfvolumn/','sse_300_info':'https://www.sse.com.cn/assortment/fund/list/etfinfo/basic/index.shtml?FUNDID=510300','nffund':'https://www.nffund.com/main/nffund/personal-financing/detail.shtml?fundCode=510500','efund':'https://static.efunds.com.cn/html/fund/159915_fundinfo.htm','em300':'https://fund.eastmoney.com/pingzhongdata/510300.js','em500':'https://fund.eastmoney.com/pingzhongdata/510500.js','emgrowth':'https://fund.eastmoney.com/pingzhongdata/159915.js'}
out=[]
for name,u in urls.items():
 p=O/(name+('.js' if name.startswith('em') else '.html'))
 try:
  req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'*/*','Referer':'https://fund.eastmoney.com/' if name.startswith('em') else u})
  with urllib.request.urlopen(req,timeout=30) as f:b=f.read();status=f.status
  p.write_bytes(b);t=b.decode('utf8','replace')
  row=dict(name=name,url=u,bytes=len(b),status=status,sha=hashlib.sha256(b).hexdigest(),nav='Data_netWorthTrend' in t,source_scripts=re.findall(r'<script[^>]*src=["\']([^"\']+)',t,re.I)[-25:]);out.append(row);print(name,status,len(b),row['nav'],row['source_scripts'],flush=True)
 except Exception as e:out.append(dict(name=name,url=u,error=str(e)));print(name,str(e),flush=True)
 time.sleep(1.2)
(O/'probe_manifest.json').write_text(json.dumps(out,indent=2))

