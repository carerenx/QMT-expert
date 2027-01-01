from pathlib import Path
import sys,json,hashlib,tempfile,types,math,itertools
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_lot_rescue_continuous_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
try:import numba
except ModuleNotFoundError:
 mod=types.ModuleType('numba')
 def njit(*a,**k):
  if len(a)==1 and callable(a[0]) and not k:return a[0]
  return lambda f:f
 mod.njit=njit;sys.modules['numba']=mod
import pyarrow as pa
_unreg=pa.unregister_extension_type
def compat(name):
 try:return _unreg(name)
 except pa.ArrowKeyError:
  if name!='arrow.py_extension_type':raise
pa.unregister_extension_type=compat
from omission_core import load
from paired_replay_core import simulate
import budget_checkpoint as bc
src_names=['budget_checkpoint.py','buffered_core.py','paired_replay_core.py','paper_session_core.py','order_journal.py'];hashes={k:hashlib.sha256((SRC/k).read_bytes()).hexdigest() for k in src_names}
original=bc.allocate_budget;active=True;log=[]
def rescue(account,minute,codes,quotes,carry_cap=None,exposure=1.,shortage=None,entry_cap=None):
 old=original(account,minute,codes,quotes,carry_cap,exposure,shortage,entry_cap)
 if not active or account.get('mode')!='dip' or account.get('remaining')!=11 or account['positions'] or old['budget'] is None:return old
 if exposure!=.5 or entry_cap!=.25:return old
 names=[c for c in account['targets'] if c in old['budget']];assert len(names)==5
 if any(quotes[c]['volume']<=0 for c in names):return old
 nav=account['cash'];available=nav*exposure
 actual={};floor={}
 for c in names:
  q=quotes[c];gross=math.floor(min(q['reference']*1.095,q['close']*1.01)*100+1e-8)
  actual[c]=gross*(1.00052+.001*account['stress'])+max(5.,gross*.0003);floor[c]=math.ceil(actual[c]*102+1e-6)/100
 if not all(old['budget'][c]+1e-8<actual[c] for c in names) or sum(floor.values())<=available+1e-8:return old
 eligible=[c for c in names if floor[c]<=nav*.25+1e-8];chosen=None
 for k in range(len(eligible),0,-1):
  x=[x for x in itertools.combinations(eligible,k) if sum(floor[c] for c in x)<=available+1e-8]
  if x:chosen=x[0];break
 if not chosen:return old
 budget=dict.fromkeys(names,0.);budget.update({c:floor[c] for c in chosen});assert sum(budget.values())<=available+1e-6 and max(budget.values())<=nav*.25+1e-6
 old['budget']=budget;log.append(dict(day=account['day'],nav=nav,chosen=len(chosen),required_all=sum(floor.values()),actual_budget=sum(budget.values()),available=available,age=age,window=window,capital=capital));return old
bc.allocate_budget=rescue;M=load('original',O).market;results=[]
for capital,age,window in [(20000,2,10),(30000,2,10),(50000,2,10),(20000,3,0),(30000,3,0),(50000,3,0)]:
 for variant in (['base','rescue'] if capital==20000 and age==3 else ['rescue']):
  active=variant=='rescue';out=O/f'{capital}_{age}_{window}_{variant}';out.mkdir(exist_ok=True);n0=len(log)
  with tempfile.TemporaryDirectory(dir=out) as tmp:
   p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());F=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital,quote_age=age,rest_minutes=window)
  for k,v in F.items():v.to_csv(out/(k+'.csv'),index=False)
  Q=F['daily'];N=F['minutes'];B=pd.read_csv(R/'dot_pulse_capital_replay_20270102'/str(capital)/'minutes.csv');assert Q.day.tolist()==B.day.tolist() and N['mode'].tolist()==B['mode'].tolist() and N.left.tolist()==B.left.tolist() and N.picks.fillna('').tolist()==B.picks.fillna('').tolist()
  f0=(R/'dot_pulse_capital_replay_20270102'/str(capital)/'daily.csv' if age==2 else R/'dot_v193_breadth_continuous_sensitivity_20270102'/f'{capital}_base_0.20_3_0'/'daily.csv' if capital!=20000 else O/f'{capital}_{age}_{window}_base'/'daily.csv')
  old=pd.read_csv(f0);assert old.day.tolist()==Q.day.tolist();rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
  if len(log)==n0:assert np.max(abs(Q.nav-old.nav))<1e-6
  for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
   v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];results.append(dict(capital=capital,age=age,window=window,variant=variant,period=per,days=len(z),rescues=sum(x['day'] in set(z.day) for x in log[n0:]),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),end_nav=float(z.nav.iloc[-1]),base_end_nav=float(old.loc[mask,'nav'].iloc[-1]),missing=int(z.missing.sum()),base_missing=int(old.loc[mask,'missing'].sum()),blocked=int(z.blocked.sum())))
  pd.DataFrame(results).to_csv(O/'summary.csv',index=False);pd.DataFrame(log).to_csv(O/'rescue_log_local.csv',index=False);print(capital,age,window,variant,'rescues',len(log)-n0,'final',Q.nav.iloc[-1],flush=True)
bc.allocate_budget=original;assert hashes=={k:hashlib.sha256((SRC/k).read_bytes()).hexdigest() for k in src_names};(O/'result.json').write_text(json.dumps(dict(accounts=7,days=1353,source_hashes=hashes,rule='only all-five zero-lot initial dip, exactly one lot floor, max count then ranked priority, same original signals and refill'),indent=2));print(pd.DataFrame(results).query("period=='all'").to_string(index=False),flush=True)

