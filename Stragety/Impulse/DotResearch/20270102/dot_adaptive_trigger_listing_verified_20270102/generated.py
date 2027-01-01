from pathlib import Path
import sys,json,hashlib,tempfile,types,inspect,textwrap
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_adaptive_trigger_listing_verified_20270102';SRC=R.parent.parent/'Stragety'/'Impulse';BASE=R/'dot_pulse_capital_replay_20270102';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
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
import listing_core as lc,paired_replay_core as pr
assert ('000625','2021-07-01') not in lc.LISTINGS;lc.LISTINGS[('000625','2021-07-01')]=(4,'2021-07-01')
old_release=lc.release
def diagnose_release(code,day,split,quantity,calendar):
 try:return old_release(code,day,split,quantity,calendar)
 except (ValueError,AssertionError) as ex:
  print('UNVERIFIED ACTION',code,day,split,quantity,str(ex),flush=True);(O/'unverified_action.json').write_text(json.dumps(dict(code=code,day=day,split=split,quantity=quantity,error=str(ex)),indent=2));raise
lc.release=diagnose_release;pr.release=diagnose_release
import rolling_core as rc,observation_core as oc
T=pd.read_csv(R/'dot_native_adaptive_trigger_20270102/thresholds.csv').set_index('date');P=T.to_dict('index');profile='quantile_both'
def thresholds(day):
 x=P[day];a=-.04;b=.025
 if profile in ('quantile_both','quantile_dip'):a=float(x['quantile_dip'])
 if profile in ('quantile_both','quantile_jump'):b=float(x['quantile_jump'])
 if profile=='vol_both':a=float(x['vol_dip']);b=float(x['vol_jump'])
 assert a<=-.02 and b>=.0125;return a,b
orig=rc.observe;source=SRC/'observation_core.py';sha=hashlib.sha256(source.read_bytes()).hexdigest();f=textwrap.dedent(inspect.getsource(orig));assert f.count('long_move<-.04')==2 and f.count('short_move>.025')==1;f=f.replace('    valid = (np.median','    dip_threshold,jump_threshold=thresholds(sessions[-1])\n    valid = (np.median').replace('long_move<-.04','long_move<dip_threshold').replace('short_move>.025','short_move>jump_threshold');scope=oc.__dict__.copy();scope['thresholds']=thresholds;exec(compile(f,'isolated_adaptive_observation','exec'),scope);rc.observe=scope['observe']
M=load('original',O).market;records=[];issues=[];entry=[]
for capital,profile in [(50000,'vol_both'),(30000,'vol_both')]:
 out=O/f'{capital}_{profile}';out.mkdir(exist_ok=True)
 try:
  with tempfile.TemporaryDirectory(dir=out) as tmp:
   q=Path(tmp).resolve();assert q.is_relative_to(out.resolve());frames=simulate(q/'account.db',M,'strict','2021-01-06',capital=capital)
 except (AssertionError,ValueError,KeyError,IndexError) as ex:
  issues.append(dict(capital=capital,policy=profile,error=type(ex).__name__+': '+str(ex)));print('blocked',issues[-1],flush=True);continue
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and len(Q)==1353 and N.day.tolist()==oldm.day.tolist()
 fresh=N[((N['mode']=='dip')&(N.left==11))|((N['mode']=='jump')&(N.left==2))];base_fresh=oldm[((oldm['mode']=='dip')&(oldm.left==11))|((oldm['mode']=='jump')&(oldm.left==2))]
 es=set(zip(fresh.day,fresh['mode']));bs=set(zip(base_fresh.day,base_fresh['mode']));new=es-bs;removed=bs-es
 for day,k in sorted(new):entry.append(dict(capital=capital,policy=profile,day=day,mode=k,kind='new'))
 for day,k in sorted(removed):entry.append(dict(capital=capital,policy=profile,day=day,mode=k,kind='removed'))
 rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]+[(str(y),Q.day.str.startswith(str(y))) for y in range(2021,2027)]:
  v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];bb=old.loc[mask];e=fresh[fresh.day.isin(z.day)];records.append(dict(capital=capital,policy=profile,period=per,days=len(z),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),base_cash=(bb.cash/bb.nav).mean(),new_entries=sum(day in set(z.day) for day,k in new),removed_entries=sum(day in set(z.day) for day,k in removed),dip_entries=int((e['mode']=='dip').sum()),jump_entries=int((e['mode']=='jump').sum()),missing=int(z.missing.sum()),blocked=int(z.blocked.sum()),end_nav=float(z.nav.iloc[-1]),base_end_nav=float(bb.nav.iloc[-1]),order_count=int(N.loc[mask,'orders'].sum())))
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False);pd.DataFrame(entry,columns=['capital','policy','day','mode','kind']).to_csv(O/'clock_difference.csv',index=False);print(capital,profile,'final',Q.nav.iloc[-1],'new',len(new),'removed',len(removed),flush=True)
rc.observe=orig;assert hashlib.sha256(source.read_bytes()).hexdigest()==sha;(O/'issues.json').write_text(json.dumps(issues,indent=2));(O/'result.json').write_text(json.dumps(dict(planned=2,completed=2-len(issues),observation_sha=sha,method='only frozen alternate thresholds in isolated original observation using both source checks; all ranking, confirmation and executor kept'),indent=2));print(pd.DataFrame(records).query("period=='all'").to_string(index=False) if records else issues,flush=True)

