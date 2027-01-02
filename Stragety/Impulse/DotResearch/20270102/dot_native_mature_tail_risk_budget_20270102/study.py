from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_mature_tail_risk_budget_20270102';O.mkdir(exist_ok=True)
src=R/'dot_cffex_spot_index_source_20270102/spot_daily.csv';S=pd.read_csv(src,dtype={'code':str});S=S[S.code=='sh.000300'].sort_values('date').reset_index(drop=True);r=np.log(S.close/S.preclose);days=S.date.tolist();assert len(days)==1697
p=[]
for h,th in [(3,-.02),(12,-.05)]:
 z=np.expm1(r.rolling(h).sum().shift(-h));v=(z<th).astype(float);v[z.isna()]=np.nan
 for j,day in enumerate(days):
  past=v.iloc[max(0,j-h-120):max(0,j-h)];q=float((past.sum()+1)/(len(past)+2)) if len(past)==120 and past.notna().all() else np.nan
  p.append(dict(date=day,horizon=h,threshold=th,prob=q,history=len(past),last_label_maturity=days[j-1] if len(past) else '',actual=z.iloc[j],factor=1. if not np.isfinite(q) or q<=.1 else .5))
F=pd.DataFrame(p);F.to_csv(O/'forecast.csv',index=False)
protocol=dict(scope='native unchanged target selection/clock, mature rolling 120 observations of forward index tails: next3 below -2% and next12 below -5%, fixed half budget if risk >10%; use previous-day forecast only, no future labels and no fitting; neutral if unavailable. Compare prior event-matched constant mean separately by pulse mode, fixed .75, dip-only, full baseline. 3w/5w, exact native journal historical 2021-26. No actual broker.',reason='rolling prior calibration improves historic 20d downside forecast, but recent out of time evidence mixed; direct trading test required. Different horizons are prespecified economically useful risk thresholds.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
BASE=R/'dot_pulse_capital_replay_20270102';s=(R/'dot_v193_breadth_continuous_20270102/study.py').read_text(encoding='utf-8-sig').split("M=load('original',O).market;")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_mature_tail_risk_budget_20270102'")
exec(compile(s,'isolated_tail_risk','exec'),globals())
P=F.set_index(['date','horizon']).to_dict('index');prev=dict(zip(days[1:],days[:-1]));history={};profile='dynamic';factor_log=[]
def roll_tail(previous,current,signal):
 orig_roll(previous,current,signal);mode=current['mode'];left=current['remaining'];day=current['day']
 if mode in ['dip','jump']:
  if left=={'dip':11,'jump':2}[mode]:
   h=12 if mode=='dip' else 3;v=P[prev[day],h];a=v['factor'];prior=history.setdefault(mode,[])
   k=a if profile=='dynamic' or profile=='dip_only' and mode=='dip' else 1. if profile=='dip_only' else float(np.mean(prior)) if profile=='prior_constant' and prior else .75
   prior.append(a);current['research_factor']=k;factor_log.append(dict(day=day,mode=mode,capital=capital,profile=profile,prob=v['prob'],forecast_date=prev[day],factor=k,raw_factor=a))
  else:current['research_factor']=previous['research_factor']
 else:current['research_factor']=1.
bc.roll_policy=roll_tail
M=load('original',O).market;records=[]
for capital in [30000,50000]:
 for profile in ['dynamic','prior_constant','uniform','dip_only']:
  history.clear();out=O/f'{capital}_{profile}';out.mkdir(exist_ok=True);n0=len(factor_log)
  with tempfile.TemporaryDirectory(dir=out) as tmp:
   p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
  for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
  Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv')
  assert Q.day.tolist()==old.day.tolist() and len(Q)==1353
  assert N.day.tolist()==oldm.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
  assert len(factor_log)-n0==60
  rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
  for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
   v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];f0=[f for f in factor_log[n0:] if f['day'] in set(z.day)]
   records.append(dict(capital=capital,profile=profile,period=per,days=len(z),entries=len(f0),mean_factor=np.mean([x['factor'] for x in f0]),scaled=sum(x['factor']<1-1e-12 for x in f0),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),missing=int(z.missing.sum()),end_nav=float(z.nav.iloc[-1]),orders=int(N.loc[mask,'orders'].sum())))
  pd.DataFrame(records).to_csv(O/'summary.csv',index=False);pd.DataFrame(factor_log).to_csv(O/'factors.csv',index=False);print(capital,profile,Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};(O/'result.json').write_text(json.dumps(dict(accounts=8,days=1353,source_sha=hashlib.sha256(src.read_bytes()).hexdigest(),sources=hashes),indent=2));print(pd.DataFrame(records).query("period=='all'").round(5).to_string(index=False),flush=True)

