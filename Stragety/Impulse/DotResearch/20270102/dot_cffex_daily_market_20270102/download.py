from pathlib import Path
import pandas as pd,numpy as np,urllib.request,urllib.error,json,hashlib,re,time,io
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_daily_market_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);probe=R/'dot_cffex_daily_probe_20270102'
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));P=pd.read_csv(R/'v193/original/strict/minutes.csv');p=P[((P['mode']=='dip')&(P.left==11))|((P['mode']=='jump')&(P.left==2))];dates0={d[d.get_loc(pd.Timestamp(v))-1].strftime('%Y%m%d') for v in p.day};Q=pd.read_csv(R/'dot_pulse_breadth_2020_extra_20270102'/'events.csv');dates0|={pd.Timestamp(v).strftime('%Y%m%d') for v in Q.prior};weekly=set(pd.Series(d,index=d).groupby(d.to_period('W-FRI')).max().dt.strftime('%Y%m%d'));all_dates=set(d.strftime('%Y%m%d'));order=sorted(dates0)+sorted(weekly-dates0)+sorted(all_dates-weekly-dates0);assert len(order)==1697 and len(set(order))==1697
manifest=[];new=0
for i,dd in enumerate(order):
 p=raw/(dd+'.csv');url='http://www.cffex.com.cn/sj/hqsj/rtj/'+dd[:6]+'/'+dd[6:]+'/'+dd+'_1.csv'
 if not p.exists() and (probe/p.name).exists():p.write_bytes((probe/p.name).read_bytes())
 if not p.exists():
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'http://www.cffex.com.cn/rtj/'})
  with urllib.request.urlopen(req,timeout=25) as f:b=f.read()
  text=b.decode('gb18030',errors='strict');assert '\u5408\u7ea6\u4ee3\u7801' in text and '\u4eca\u7ed3\u7b97' in text and len(b)>2000
  p.write_bytes(b);new+=1;time.sleep(1.2)
 b=p.read_bytes();text=b.decode('gb18030',errors='strict');TAB=pd.read_csv(io.StringIO(text),dtype=str);c=TAB.iloc[:,0].str.strip();assert c.str.match(r'^IF\d{4}$').sum()>=3 and c.str.match(r'^IO\d{4}-[CP]-\d+$').sum()>10
 manifest.append(dict(date=dd,url=url,rows=len(TAB),sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),priority='pulse' if dd in dates0 else 'weekly' if dd in weekly else 'daily'))
 if (i+1)%25==0 or i+1==len(dates0):
  (O/'source_manifest_partial.json').write_text(json.dumps(manifest,indent=2));print('CFFEX actual dates',i+1,len(order),'requests',new,flush=True)
 if i+1==len(dates0):(O/'pulse_source_manifest.json').write_text(json.dumps(manifest,indent=2))
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));print('CFFEX complete',len(manifest),new,flush=True)

