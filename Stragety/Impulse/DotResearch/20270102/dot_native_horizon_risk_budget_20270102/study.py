from pathlib import Path
import sys,json,hashlib,tempfile,types,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_horizon_risk_budget_20270102';O.mkdir(exist_ok=True);B0=R/'dot_v193_breadth_continuous_20270102';BASE=R/'dot_pulse_capital_replay_20270102';src=R/'dot_horizon_native_risk_forecast_20270102'
s=(B0/'study.py').read_text(encoding='utf-8-sig').split("M=load('original',O).market;")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_horizon_risk_budget_20270102'")
exec(compile(s,'isolated_native_budget_setup','exec'),globals())
F=pd.read_csv(src/'forecast_daily.csv');D=pd.read_csv(R/'dot_cffex_spot_index_source_20270102/spot_daily.csv',dtype={'code':str});d=list(D[D.code=='sh.000300'].date);prev=dict(zip(d[1:],d[:-1]));F=F.set_index(['date','horizon']);P=F.to_dict('index');profile='har_both';factor_log=[]
def factor(day,mode):
 h=12 if mode=='dip' else 3
 v=P.get((prev[day],h))
 if v is None:
  assert day<'2022-01-05';return 1.
 if profile=='har_dip' and mode!='dip' or profile=='har_jump' and mode!='jump':return 1.
 k='trailing_factor' if profile=='trailing_both' else 'prospective_constant' if profile=='prior_constant' else 'har_factor'
 val=float(v[k]);assert 0<val<=1
 return val
def roll_risk(previous,current,signal):
 orig_roll(previous,current,signal)
 mode=current['mode'];left=current['remaining']
 if mode in ['dip','jump']:
  if left=={'dip':11,'jump':2}[mode]:
   v=factor(current['day'],mode);current['research_factor']=v;current['research_entry_day']=current['day'];factor_log.append(dict(day=current['day'],mode=mode,profile=profile,capital=capital,forecast_date=prev[current['day']],factor=v))
  else:current['research_factor']=previous['research_factor'];current['research_entry_day']=previous['research_entry_day']
 else:current['research_factor']=1.
bc.roll_policy=roll_risk
M=load('original',O).market;records=[]
for capital,profile in [(50000,'har_both'),(50000,'trailing_both'),(50000,'prior_constant'),(50000,'har_dip'),(50000,'har_jump'),(30000,'har_both'),(30000,'trailing_both'),(30000,'prior_constant')]:
 name=f'{capital}_{profile}';out=O/name;out.mkdir(exist_ok=True);n0=len(factor_log)
 with tempfile.TemporaryDirectory(dir=out) as tmp:
  p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and len(Q)==1353
 assert N.day.tolist()==oldm.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
 assert len(factor_log)-n0==60
 rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
 for per,mask in [('2021',Q.day<'2022-01-01'),('early',(Q.day>='2022-01-01')&(Q.day<'2024-01-01')),('recent',Q.day>='2024-01-01'),('oot',Q.day>='2022-01-01'),('all',np.ones(len(Q),bool))]:
  v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];bb=old.loc[mask];f0=[f for f in factor_log[n0:] if f['day'] in set(z.day)]
  records.append(dict(capital=capital,policy=profile,period=per,days=len(z),entries=len(f0),mean_factor=np.mean([x['factor'] for x in f0]) if f0 else None,scaled=sum(x['factor']<1-1e-12 for x in f0),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),base_cash=(bb.cash/bb.nav).mean(),missing=int(z.missing.sum()),base_missing=int(bb.missing.sum()),blocked=int(z.blocked.sum()),end_nav=float(z.nav.iloc[-1]),base_end_nav=float(bb.nav.iloc[-1]),order_count=int(N.loc[mask,'orders'].sum())))
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False);pd.DataFrame(factor_log).to_csv(O/'factors_aggregate.csv',index=False);print(name,'final',Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};(O/'result.json').write_text(json.dumps(dict(accounts=8,days_per_account=1353,forecast_hash=hashlib.sha256((src/'forecast_daily.csv').read_bytes()).hexdigest(),sources=hashes,method='exact continuous native original; only entry and confirmed refill scale; annual frozen previous-day horizon-matched calibrated HAR, trailing risk, prospective constant; all target and timing unchanged'),indent=2));print(pd.DataFrame(records).query("period=='oot'").to_string(index=False),flush=True)

