from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,gzip,time,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_stock_margin_monthly_20270102';O.mkdir(exist_ok=True);rawdir=O/'raw';rawdir.mkdir(exist_ok=True)
S=R/'dot_exchange_margin_20270102';meta=json.loads((S/'source.json').read_text());raw=(S/'sse_summary_raw.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==meta['sha256']
v=json.loads(raw);Q=pd.DataFrame(v.get('result') or v['pageHelp']['data']);Q['date']=pd.to_datetime(Q.opDate,format='%Y%m%d');Q=Q.sort_values('date');Q=Q[(Q.date>='2020-01-01')&(Q.date<='2026-12-31')]
dates=Q.groupby(Q.date.dt.to_period('M')).date.max().dt.strftime('%Y%m%d').tolist();assert len(dates)==84
(O/'planned_dates.json').write_text(json.dumps(dates,indent=2))
ref='https://www.sse.com.cn/market/othersdata/margin/detail/'
base='https://query.sse.com.cn/marketdata/tradedata/queryMargin.do?'
def download(day,page):
 params={"isPagination":"true","tabType":"mxtype","detailsDate":day,"pageHelp.pageSize":2000,"pageHelp.pageNo":page,"pageHelp.beginPage":page,"pageHelp.cacheSize":1,"pageHelp.endPage":page}
 url=base+urllib.parse.urlencode(params);p=rawdir/f'{day}_{page}.json.gz'
 if p.exists():b=gzip.decompress(p.read_bytes())
 else:
  for attempt in range(2):
   try:
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':ref}),timeout=45) as r:b=r.read()
    t=json.loads(b);P=t['pageHelp'];xs=t.get('result') or P.get('data') or [];assert xs and all(x['opDate']==day and x['stockCode'] for x in xs)
    p.write_bytes(gzip.compress(b,compresslevel=6,mtime=0));time.sleep(1.7);break
   except Exception:
    if attempt:raise
    time.sleep(12)
 t=json.loads(b);P=t['pageHelp'];xs=t.get('result') or P.get('data') or [];assert xs and all(x['opDate']==day and x['stockCode'] for x in xs)
 return xs,int(P['total']),dict(date=day,page=page,url=url,raw_bytes=len(b),raw_sha256=hashlib.sha256(b).hexdigest(),page_rows=len(xs),reported_total=int(P['total']))
out=[];audit=[];manifest=[]
for i,day in enumerate(dates):
 try:
  a,n,m=download(day,1);manifest.append(m)
  for page in range(2,(n+1999)//2000+1):
   b,nt,m=download(day,page);assert nt==n;manifest.append(m);a+=b
  assert len(a)==n and len({x['stockCode'] for x in a})==n
  assert all(x['rzye'] is not None and x['rzye']>=0 for x in a)
  total=float(Q.loc[Q.opDate==day,'rzye'].iloc[0]);detail=sum(x['rzye'] for x in a)
  audit.append(dict(date=day,rows=n,detail_total=detail,summary_total=total,coverage_ratio=detail/total))
  out+=a
  if (i+1)%5==0:print('monthly official detail',i+1,'/',len(dates),'rows',len(out),flush=True)
 except Exception as e:
  audit.append(dict(date=day,error=str(e)));print('FAILED',day,type(e).__name__,str(e),flush=True)
  if sum('error' in x for x in audit)>=3:break
 (O/'source_manifest.json').write_text(json.dumps(manifest,indent=2))
 pd.DataFrame(audit).to_csv(O/'download_audit.csv',index=False)
pd.DataFrame(out).to_csv(O/'stock_margin_monthly.csv',index=False)
print('complete',len([x for x in audit if 'error' not in x]),'dates',len(out),'rows',flush=True)
