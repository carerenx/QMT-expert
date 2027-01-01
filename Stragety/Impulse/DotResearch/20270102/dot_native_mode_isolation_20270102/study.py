from pathlib import Path
import sys,json,hashlib,tempfile,types,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_mode_isolation_20270102';O.mkdir(exist_ok=True);B0=R/'dot_v193_breadth_continuous_20270102';BASE=R/'dot_pulse_capital_replay_20270102'
s=(B0/'study.py').read_text(encoding='utf-8-sig').split("M=load('original',O).market;")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_mode_isolation_20270102'")
exec(compile(s,'isolated_native_mode_control','exec'),globals())
profile='dip_only';log=[]
def roll_mode(previous,current,signal):
 orig_roll(previous,current,signal);mode=current['mode'];left=current['remaining']
 if mode in ['dip','jump']:
  if left=={'dip':11,'jump':2}[mode]:
   v=0. if profile=='dip_only' and mode=='jump' or profile=='jump_only' and mode=='dip' else .5 if profile=='jump_half' and mode=='jump' else 1.;current['research_factor']=v;current['research_entry_day']=current['day'];log.append(dict(capital=capital,policy=profile,day=current['day'],mode=mode,factor=v))
  else:current['research_factor']=previous['research_factor'];current['research_entry_day']=previous['research_entry_day']
 else:current['research_factor']=1.
bc.roll_policy=roll_mode
(O/'protocol.json').write_text(json.dumps(dict(rule='keep all original dip/jump decisions, targets and holding lock. Only cash allocated by mode: dip-only, jump-only, half jump. Exact native continuous ledger, no quota, no release of lock to create new opportunity. Not optimized; independent date sample still limited.',comparison='existing exact continuous baseline; same initial capital; 2021-26; actual trade, risk and omissions'),indent=2))
M=load('original',O).market;records=[]
for capital,profile in [(50000,'dip_only'),(50000,'jump_only'),(50000,'jump_half'),(30000,'dip_only'),(30000,'jump_only'),(30000,'jump_half')]:
 name=f'{capital}_{profile}';out=O/name;out.mkdir(exist_ok=True);n0=len(log)
 with tempfile.TemporaryDirectory(dir=out) as tmp:
  p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and len(Q)==1353
 assert N.day.tolist()==oldm.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist() and len(log)-n0==60
 rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]+[(str(y),Q.day.str.startswith(str(y))) for y in range(2021,2027)]:
  v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];bb=old.loc[mask];records.append(dict(capital=capital,policy=profile,period=per,days=len(z),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),base_cash=(bb.cash/bb.nav).mean(),missing=int(z.missing.sum()),base_missing=int(bb.missing.sum()),end_nav=float(z.nav.iloc[-1]),base_end_nav=float(bb.nav.iloc[-1]),order_count=int(N.loc[mask,'orders'].sum()),daily_vol=float(rr[mask].std()*np.sqrt(252)),base_daily_vol=float(bo[mask].std()*np.sqrt(252))))
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False);pd.DataFrame(log).to_csv(O/'mode_aggregate.csv',index=False);print(name,'final',Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};(O/'result.json').write_text(json.dumps(dict(accounts=6,days_per_account=1353,sources=hashes,method='cash-funded isolation only, keep original signal clock and targets'),indent=2));print(pd.DataFrame(records).query("period=='all'").to_string(index=False),flush=True)

