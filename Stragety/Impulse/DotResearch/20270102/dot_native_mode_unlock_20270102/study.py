from pathlib import Path
import sys,json,hashlib,tempfile,types
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_mode_unlock_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';BASE=R/'dot_pulse_capital_replay_20270102';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
try:import numba
except ModuleNotFoundError:
 mod=types.ModuleType('numba')
 def njit(*a,**k):
  if len(a)==1 and callable(a[0]):return a[0]
  return lambda f:f
 mod.njit=njit;sys.modules['numba']=mod
import pyarrow as pa
u=pa.unregister_extension_type
def compat(name):
 try:return u(name)
 except pa.ArrowKeyError:
  if name!='arrow.py_extension_type':raise
pa.unregister_extension_type=compat
from omission_core import load
from paired_replay_core import simulate
import paired_journal_core as pj
orig=pj.derive;mode_allow='dip';events=[]
names=['paired_journal_core.py','order_journal.py','budget_checkpoint.py','paired_replay_core.py','rolling_core.py','observation_core.py'];hashes={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
def derive(db,previous,config,data):
 signal,second=orig(db,previous,config,data)
 raw=signal['mode'];left=signal['remaining']
 if raw in ['dip','jump'] and raw!=mode_allow:
  # Only remove the fresh disallowed mode AFTER both original exact source observations agreed.
  assert previous['remaining']==0 and left=={'dip':11,'jump':2}[raw]
  signal=dict(date=signal['date'],codes=signal['codes'],version=signal['version'],mode='cash',remaining=0,targets=[])
  events.append(dict(capital=capital,policy=mode_allow,day=signal['date'],raw_mode=raw,action='suppressed'))
 elif raw==mode_allow and left=={'dip':11,'jump':2}[raw]:
  events.append(dict(capital=capital,policy=mode_allow,day=signal['date'],raw_mode=raw,action='entered'))
 return signal,second
pj.derive=derive
(O/'protocol.json').write_text(json.dumps(dict(rule='only suppress the fresh disallowed mode after exact original dual-source agreement; do not reserve its holding lock; permitted mode unchanged selection, confirmation, and execution; compare original and preserved-clock isolation. Isolated offline wrapper, no live order.',source_hashes=hashes),indent=2))
M=load('original',O).market;records=[];issues=[];entry=[]
for capital,mode_allow in [(50000,'dip'),(50000,'jump'),(30000,'dip'),(30000,'jump')]:
 out=O/f'{capital}_{mode_allow}';out.mkdir(exist_ok=True);n0=len(events)
 try:
  with tempfile.TemporaryDirectory(dir=out) as tmp:
   q=Path(tmp).resolve();assert q.is_relative_to(out.resolve());frames=simulate(q/'account.db',M,'strict','2021-01-06',capital=capital)
 except (AssertionError,ValueError,KeyError) as ex:
  issues.append(dict(capital=capital,mode=mode_allow,error=type(ex).__name__+': '+str(ex),last_event=events[-1] if len(events)>n0 else None));print('blocked',issues[-1],flush=True);continue
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and len(Q)==1353 and N.day.tolist()==oldm.day.tolist()
 assert set(N['mode'].unique())<=set(['cash',mode_allow])
 fresh=N[(N['mode']==mode_allow)&(N.left==(11 if mode_allow=='dip' else 2))];base_fresh=oldm[(oldm['mode']==mode_allow)&(oldm.left==(11 if mode_allow=='dip' else 2))];new=set(fresh.day)-set(base_fresh.day);removed=set(base_fresh.day)-set(fresh.day)
 entry.extend(dict(capital=capital,mode=mode_allow,day=x,kind='new') for x in sorted(new));entry.extend(dict(capital=capital,mode=mode_allow,day=x,kind='removed') for x in sorted(removed))
 rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]+[(str(y),Q.day.str.startswith(str(y))) for y in range(2021,2027)]:
  v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];bb=old.loc[mask];records.append(dict(capital=capital,mode=mode_allow,period=per,days=len(z),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),base_cash=(bb.cash/bb.nav).mean(),new_entries=len(new&set(z.day)),removed_entries=len(removed&set(z.day)),entries=int(fresh.day.isin(z.day).sum()),original_entries=int(base_fresh.day.isin(z.day).sum()),missing=int(z.missing.sum()),blocked=int(z.blocked.sum()),end_nav=float(z.nav.iloc[-1]),base_end_nav=float(bb.nav.iloc[-1]),order_count=int(N.loc[mask,'orders'].sum())))
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False);print(capital,mode_allow,'final',Q.nav.iloc[-1],'new',len(new),'removed',len(removed),flush=True)
pj.derive=orig;assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};pd.DataFrame(events).to_csv(O/'event_aggregate.csv',index=False);pd.DataFrame(entry,columns=['capital','mode','day','kind']).to_csv(O/'clock_difference.csv',index=False);(O/'issues.json').write_text(json.dumps(issues,indent=2));(O/'result.json').write_text(json.dumps(dict(planned=4,completed=4-len(issues),source_hashes=hashes,method='actual allowed mode decisions only, no artificial signal lock for removed mode'),indent=2));print(pd.DataFrame(records).query("period=='all'").to_string(index=False) if records else issues,flush=True)

