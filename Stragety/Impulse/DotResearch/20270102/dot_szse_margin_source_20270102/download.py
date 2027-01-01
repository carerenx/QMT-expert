from pathlib import Path
import pandas as pd,numpy as np,urllib.request,urllib.parse,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_szse_margin_source_20270102';raw=O/'raw';raw.mkdir(exist_ok=True)
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));P=pd.read_csv(R/'v193/original/strict/minutes.csv');p=P[((P['mode']=='dip')&(P.left==11))|((P['mode']=='jump')&(P.left==2))];dates0={str(d[d.get_loc(pd.Timestamp(v))-1].date()) for v in p.day};Q=pd.read_csv(R/'dot_pulse_breadth_2020_extra_20270102'/'events.csv');dates0|={str(pd.Timestamp(v).date()) for v in Q.prior};weekly=set(pd.Series(d,index=d).groupby(d.to_period('W-FRI')).max().dt.strftime('%Y-%m-%d'));all_dates=set(d.strftime('%Y-%m-%d'));order=sorted(dates0)+sorted(weekly-dates0)+sorted(all_dates-weekly-dates0);assert len(order)==1697 and len(set(order))==1697
manifest=[];out=[];requested=0
fields={'jrrzmr':'finance_buy_100m','jrrzye':'finance_balance_100m','jrrjmc':'short_sell_100m_units','jrrjyl':'short_balance_100m_units','jrrjye':'short_balance_100m','jrrzrjye':'total_balance_100m'}
for i,dd in enumerate(order):
 p=raw/(dd+'.json')
 if not p.exists() and (O/p.name).exists():p.write_bytes((O/p.name).read_bytes())
 if not p.exists():
  u='https://www.szse.cn/api/report/ShowReport/data?'+urllib.parse.urlencode({'SHOWTYPE':'JSON','CATALOGID':'1837_xxpl','txtDate':dd,'tab1PAGENO':'1','random':'0.7425245522795993'});req=urllib.request.Request(u,headers={'Referer':'https://www.szse.cn/disclosure/margin/margin/index.html','User-Agent':'Mozilla/5.0'})
  with urllib.request.urlopen(req,timeout=25) as f:b=f.read()
  z=json.loads(b);assert len(z)>0 and 'metadata' in z[0] and 'data' in z[0];p.write_bytes(b);requested+=1;time.sleep(1.2)
 b=p.read_bytes();z=json.loads(b)[0];q=z['data'];actual=z['metadata']['subname'];valid=len(q)==1 and actual==dd
 if len(q) and not valid:raise RuntimeError((dd,actual,len(q)))
 if valid:
  x=q[0];assert all(k in x for k in fields);a={v:float(x[k].replace(',','')) for k,v in fields.items()};err=a['finance_balance_100m']+a['short_balance_100m']-a['total_balance_100m'];assert abs(err)<=.0201;out.append(dict(date=dd,rounding_residual_100m=err,**a))
 manifest.append(dict(date=dd,actual_date=actual,rows=len(q),valid=valid,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),priority='pulse' if dd in dates0 else 'weekly' if dd in weekly else 'daily'))
 if (i+1)%25==0 or i+1==len(dates0):
  (O/'source_manifest_partial.json').write_text(json.dumps(manifest,indent=2));pd.DataFrame(out).to_csv(O/'partial_summary.csv',index=False);print('SZSE official dates',i+1,len(order),'valid',len(out),'requests',requested,flush=True)
 if i+1==len(dates0):
  (O/'pulse_source_manifest.json').write_text(json.dumps(manifest,indent=2));pd.DataFrame(out).to_csv(O/'pulse_summary.csv',index=False)
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));pd.DataFrame(out).sort_values('date').to_csv(O/'daily_summary.csv',index=False);print('complete',len(manifest),'valid',len(out),flush=True)

