from pathlib import Path
import sys,json,hashlib,tempfile,types,inspect,textwrap,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_v193_breadth_continuous_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
names=['paired_replay_core.py','paper_session_core.py','rematch_core.py','order_journal.py','order_guard.py','recovery_checkpoint.py','budget_checkpoint.py','recovery_core.py','minute_checkpoint.py','listing_core.py','omission_core.py','selection_core.py','capital_core.py','main_data.py'];hashes={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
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
import budget_checkpoint as bc,minute_checkpoint as mc
from recovery_core import add_budget
mapfile=R/'dot_v193_breadth_extra_20270102'/'v193_breadth_map.csv';B=pd.read_csv(mapfile);assert len(B)==23 and B.broad.sum()==9;broad=dict(zip(B.day,B.broad))
orig_roll=bc.roll_policy;orig_pin=bc.pin_budget
policy='base'
def factor(day):
 if day not in broad:raise ValueError('missing pre-observed breadth for native fresh dip '+day)
 return {'base':1.,'broad_only':1. if broad[day] else 0.,'half_narrow':1. if broad[day] else .5,'uniform_75':.75}[policy]
def roll(previous,current,signal):
 orig_roll(previous,current,signal)
 if current['mode']=='dip':
  if current['remaining']==11:current['research_factor']=factor(current['day']);current['research_breadth_day']=current['day']
  else:current['research_factor']=previous['research_factor'];current['research_breadth_day']=previous['research_breadth_day']
 else:current['research_factor']=1.
def scaled_refill(cash,opening,targets,quotes,fac):
 if fac==1:return add_budget(cash,opening,targets,quotes)
 vals={c:opening.get(c,0)*quotes[c]['close'] for c in targets};slot=(cash+math.fsum(vals.values()))*fac/5;gaps={c:max(0.,slot-vals[c]) for c in targets};total=math.fsum(gaps.values());ans={c:v*(min(1.,cash/total) if total else 0.) for c,v in gaps.items()};assert math.fsum(ans.values())<=cash+1e-6;return ans
# Only in-memory isolated source substitution. Native order router, journal and receipt state machine remain identical.
s=textwrap.dedent(inspect.getsource(orig_pin));assert s.count('ratio = exposure(state)')==1 and s.count('add_budget(state["cash"],state["positions"],state["targets"],quotes)')==1
s=s.replace('ratio = exposure(state)','ratio = exposure(state)*state.get("research_factor",1.)').replace('add_budget(state["cash"],state["positions"],state["targets"],quotes)','scaled_refill(state["cash"],state["positions"],state["targets"],quotes,state.get("research_factor",1.))')
scope=bc.__dict__.copy();scope['scaled_refill']=scaled_refill;exec(compile(s,'isolated_breadth_pin_budget','exec'),scope);bc.pin_budget=scope['pin_budget'];mc.pin_budget=bc.pin_budget;bc.roll_policy=roll
M=load('original',O).market;records=[];base0=R/'dot_pulse_capital_replay_20270102'
for capital,policy0 in [(50000,'base'),(50000,'broad_only'),(50000,'half_narrow'),(50000,'uniform_75'),(30000,'broad_only'),(30000,'half_narrow')]:
 policy=policy0;out=O/f'{capital}_{policy}';out.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory(dir=out) as tmp:
  p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(base0/str(capital)/'daily.csv');oldm=pd.read_csv(base0/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and len(Q)==1353
 # With signal holding clock unchanged, target/mode must match original regardless of cash policy.
 assert N.day.tolist()==oldm.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
 if policy=='base':
  err=float(np.max(abs(Q.nav-old.nav)));assert err<1e-7;print('native reproduction',err,flush=True)
 r=Q.nav.pct_change();r.iloc[0]=Q.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
  v=np.r_[1,np.cumprod(1+r[mask])];z=Q.loc[mask];records.append(dict(capital=capital,policy=policy,period=per,days=len(z),net=v[-1]-1,annual=v[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),cash=(z.cash/z.nav).mean(),stranded=int(z.stranded.sum()),missing=int(z.missing.sum()),end_nav=float(z.nav.iloc[-1]),order_count=int(N.loc[mask,'orders'].sum())))
 print(capital,policy,'final',Q.nav.iloc[-1],flush=True)
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};(O/'result.json').write_text(json.dumps(dict(accounts=6,days_per_account=1353,breadth_hash=hashlib.sha256(mapfile.read_bytes()).hexdigest(),sources=hashes,method='isolated exact native journal, original signal holding schedule preserved, research factor only cash budgets, no transport'),indent=2));print(pd.DataFrame(records).query("period=='all'").to_string(index=False),flush=True)

