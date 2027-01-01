from pathlib import Path
import json,urllib.request,urllib.parse,concurrent.futures
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_etf_new_time_20270102');O.mkdir(exist_ok=True)
codes=['510050','510210','510300','510500','588000','159845','159915']
def get(task):
 c,k=task; params=dict(fields1='f1,f2,f3,f4,f5,f6',fields2='f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61',ut='7eea3edcaed734bea9cbfc24409ed989',klt=k,fqt=0,beg='20260601',end='20261231',secid=('0.' if c.startswith('15') else '1.')+c,lmt=100000)
 u='https://push2his.eastmoney.com/api/qt/stock/kline/get?'+urllib.parse.urlencode(params)
 try:
  req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://quote.eastmoney.com/'})
  with urllib.request.urlopen(req,timeout=25) as r:b=r.read()
  x=json.loads(b);kline=x.get('data',{}).get('klines',[]) if x.get('data') else []
  if not kline:raise ValueError('empty data')
  (O/f'{c}_{k}.json').write_bytes(b)
  return dict(code=c,klt=k,url=u,rows=len(kline),first=kline[0].split(',')[0],last=kline[-1].split(',')[0])
 except Exception as e:return dict(code=c,klt=k,url=u,error=str(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:res=list(pool.map(get,[(c,k) for c in codes for k in [101,5]]))
(O/'source_attempt.json').write_text(json.dumps(res,indent=2),encoding='utf8')
for x in res:print(x['code'],x['klt'],x.get('rows'),x.get('first'),x.get('last'),x.get('error'),flush=True)
