from pathlib import Path
import pandas as pd,numpy as np,urllib.request,urllib.parse,urllib.error,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sse_option_daily_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);probe=R/'dot_sse_option_stats_probe_20270102'
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));assert len(d)==1697
P=pd.read_csv(R/'v193/original/strict/minutes.csv');p=P[((P['mode']=='dip')&(P.left==11))|((P['mode']=='jump')&(P.left==2))];dates0={d[d.get_loc(pd.Timestamp(v))-1].strftime('%Y%m%d') for v in p.day}
Q=pd.read_csv(R/'dot_pulse_breadth_2020_extra_20270102'/'events.csv');dates0|={pd.Timestamp(v).strftime('%Y%m%d') for v in Q.prior};weekly=set(pd.Series(d,index=d).groupby(d.to_period('W-FRI')).max().dt.strftime('%Y%m%d'));all_dates=set(d.strftime('%Y%m%d'))
order=sorted(dates0)+sorted(weekly-dates0)+sorted(all_dates-weekly-dates0);assert len(order)==1697 and len(set(order))==1697
manifest=[];new=0;start=time.monotonic()
for i,dd in enumerate(order):
 p=raw/(dd+'.json')
 if not p.exists() and (probe/p.name).exists():p.write_bytes((probe/p.name).read_bytes())
 if not p.exists():
  params={'isPagination':'true','sqlId':'COMMON_SSE_ZQPZ_YSP_QQ_SJTJ_MRTJ_CX','tradeDate':dd,'pageHelp.pageSize':'25','pageHelp.cacheSize':'1','pageHelp.pageNo':'1','jsonCallBack':'dotQuery'}
  u='https://query.sse.com.cn/commonQuery.do?'+urllib.parse.urlencode(params);r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.sse.com.cn/assortment/options/date/','Accept':'application/json,text/javascript,*/*;q=0.8'})
  with urllib.request.urlopen(r,timeout=25) as f:b=f.read()
  t=b.decode('utf8','strict');z=json.loads(t[t.index('{'):t.rindex('}')+1]);rows=z['result'];assert len(rows)>=2 and len(rows)<=25 and all(q['TRADE_DATE'].replace('-','')==dd for q in rows)
  assert len(set(q['SECURITY_CODE'] for q in rows))==len(rows) and {'510050','510300'}<=set(q['SECURITY_CODE'] for q in rows)
  p.write_bytes(b);new+=1;time.sleep(1.2)
 b=p.read_bytes();t=b.decode('utf8','strict');z=json.loads(t[t.index('{'):t.rindex('}')+1]);rows=z['result'];assert all(q['TRADE_DATE'].replace('-','')==dd for q in rows)
 manifest.append(dict(date=dd,rows=len(rows),sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),priority='pulse' if dd in dates0 else 'weekly' if dd in weekly else 'daily'))
 if (i+1)%25==0 or i+1==len(dates0):
  (O/'source_manifest_partial.json').write_text(json.dumps(manifest,indent=2));print('official option dates',i+1,len(order),'requests',new,flush=True)
 if i+1==len(dates0):
  (O/'pulse_source_manifest.json').write_text(json.dumps(manifest,indent=2))
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));print('official option source complete',len(manifest),new,flush=True)

