from pathlib import Path
import urllib.request,urllib.parse,json,concurrent.futures
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_etf_new_time_20270102')
codes=['510050','510210','510300','510500','588000','159845','159915']
def get(c):
 sym=('sz' if c.startswith('15') else 'sh')+c;p={'_var':'kline_day','param':f'{sym},day,2026-06-01,2026-12-31,640,','r':'0.751892490072597'}
 url='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?'+urllib.parse.urlencode(p)
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://gu.qq.com/'})
  with urllib.request.urlopen(req,timeout=25) as r:b=r.read()
  t=b.decode('utf8');x=json.loads(t[t.find('{'):].rstrip(';\r\n '));data=x['data'][sym];a=data['day'];assert len(a)>50
  (O/f'{c}_tx.json').write_bytes(b)
  return dict(code=c,url=url,rows=len(a),first=a[0][0],last=a[-1][0],sample=a[-1][:9])
 except Exception as e:return dict(code=c,url=url,error=str(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:res=list(pool.map(get,codes))
(O/'tx_attempt.json').write_text(json.dumps(res,indent=2),encoding='utf8')
for x in res:print(x,flush=True)
