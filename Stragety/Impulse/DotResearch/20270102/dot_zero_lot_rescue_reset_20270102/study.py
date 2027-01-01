from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,types,inspect,textwrap,itertools,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_lot_rescue_reset_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
try:import numba
except ModuleNotFoundError:
 mod=types.ModuleType('numba')
 def njit(*a,**k):
  if len(a)==1 and callable(a[0]) and not k:return a[0]
  return lambda f:f
 mod.njit=njit;sys.modules['numba']=mod
import pyarrow as pa
unreg=pa.unregister_extension_type
def compat(name):
 try:return unreg(name)
 except pa.ArrowKeyError:
  if name!='arrow.py_extension_type':raise
pa.unregister_extension_type=compat
import stress_round314 as st
from trial_cash310 import market
from check_stress314 import audit
from paired_pool307 import Study,read,quote
original=st.allocation;current_start=None;rescue_log=[]
def rescue(s,account,data,names,reserve_fn=None):
 old=original(s,account,data,names,reserve_fn)
 # Frozen pathological fallback only: first dip date, zero opening shares, no refill,
 # all five valid, every existing budget cannot purchase even one actual-cost lot.
 if s['day']!=current_start or s['mode']!='dip' or s['refill'] or s['opening'] or len(names)!=5 or reserve_fn is None:return old
 if any(data[c]['volume']<=0 or data[c]['outside'] for c in names):return old
 policy=reserve_fn.__self__;cash=account['cash'];nav=cash;available=nav*s['exposure'];priority=[c for c in s['targets'] if c in names]
 assert len(priority)==5 and s['exposure']==.5
 actual={c:policy.debit(100*st.ceiling(data[c],1)) for c in names};floors=reserve_fn(data,names)[0]
 if not all(old[c]+1e-8<actual[c] for c in names):return old
 if sum(floors.values())<=available+1e-8:return old
 feasible=[c for c in priority if floors[c]<=.25*nav+1e-8]
 candidates=[]
 for k in range(len(feasible),0,-1):
  candidates=[x for x in itertools.combinations(feasible,k) if sum(floors[c] for c in x)<=available+1e-8]
  if candidates:break
 if not candidates:return old
 # Original high-rank lexicographic priority, exact one-lot buffer only. Remaining cash intentionally unallocated.
 chosen=candidates[0];a={c:0. for c in names}
 for c in chosen:a[c]=floors[c]
 assert sum(a.values())<=available+1e-6 and max(a.values())<=nav*.25+1e-6
 rescue_log.append(dict(day=s['day'],capital=nav,scenario=policy.name,chosen=len(chosen),available=available,budget=sum(a.values()),required_all=sum(floors.values()),first_rank=priority.index(chosen[0])+1))
 return a
source=SRC/'stress_round314.py';sha=hashlib.sha256(source.read_bytes()).hexdigest();native=types.ModuleType('native312');raw=st.SOURCE.read_text(encoding='utf8');assert hashlib.sha256(raw.encode()).hexdigest()==st.DIGEST;exec(compile(raw,st.SOURCE.name,'exec'),native.__dict__)
desk,marks=market(native);cases=[r for r in read('V312_rounds.csv') if r['history']=='full' and r['start']==r['first'] and r['cents']=='5000000' and r['mode']=='dip'];assert len(cases)==19
oldref=pd.read_csv(R/'v314'/'paths.csv',dtype={'start':str});baseline=oldref.set_index(['start','cash','scenario']);out=[];validation=[]
def runset(desk,marks,cases,which,replay):
 global current_start
 for case in cases:
  current_start=case['start'];first=desk.days.index(current_start);names=case['names'].split()
  for capital in [20000,30000,50000]:
   for policy in [st.PLAN[0],st.PLAN[-1]]:
    row=dict(case,cents=str(capital*100));cache=None
    for variant in ['base','zero_lot_rescue']:
     st.allocation=original if variant=='base' else rescue
     n0=len(rescue_log)
     r,tape=replay(desk,marks,row,policy);counts=audit(tape,r,case,desk.m,desk.days,desk.iso,desk.index)
     r.update(sample=which,variant=variant,rescue_used=len(rescue_log)-n0)
     if variant=='base':
      cache=r.copy()
      if which=='old' and capital in [30000,50000]:
       x=baseline.loc[(current_start,capital,policy.name)];assert abs(float(x.net)-float(r['net']))<1e-5 and abs(float(x.fees)-r['fees'])<1e-5
     else:
      if not r['rescue_used']:
       assert all(r[k]==v for k,v in cache.items() if k not in ['variant','rescue_used']),(current_start,capital,policy.name)
      if r['rescue_used']:assert len(rescue_log)-n0==1
     out.append(r);validation.append(dict(sample=which,start=current_start,capital=capital,scenario=policy.name,variant=variant,audited=True,**counts))
    st.allocation=original
  print(which,current_start,'paths',len(out),'rescues',len(rescue_log),flush=True)
  pd.DataFrame(out).to_csv(O/'paths_summary.csv',index=False)
runset(desk,marks,cases,'old',st.replay)
A=np.load(R/'dot_ths_v312_late_round_20270102'/'material.npz');d=pd.DatetimeIndex(pd.to_datetime(A['dates']));C=list(map(str,A['codes']));m=types.SimpleNamespace(codes=C,days=d,close=A['close'],reference=A['reference'],amount=pd.DataFrame(A['amount']),bars=A['bars'],div=np.zeros(A['close'].shape),split=np.ones(A['close'].shape),sell_tax=np.full(len(d),.0005),pool='original');desk2=Study(m);marks2={c:dict(price=m.bars[:,:,j,3],traded=m.bars[:,:,j,4]>0) for j,c in enumerate(C)}
sig=json.loads((R/'dot_ths_v312_late_round_20270102'/'pretrade_signal.json').read_text());assert not sig['potential_actions'];x=textwrap.dedent(inspect.getsource(st.replay));assert x.count('desk.days.index("20260728")')==1;x=x.replace('desk.days.index("20260728")','desk.days.index("20261231")')
# Recompiled replay reads original module globals: allocation wrapper changes there, not a copied scope.
scope=st.__dict__;exec(compile(x,'isolated_end_boundary','exec'),{**scope}) # create separately below with dynamic global allocation through execute.
scope0=scope.copy();exec(compile(x,'isolated_end_boundary','exec'),scope0)
runset(desk2,marks2,[dict(start='20261119',mode='dip',names=' '.join(sig['ranked_targets']))],'new_discovery',scope0['replay'])
st.allocation=original;assert hashlib.sha256(source.read_bytes()).hexdigest()==sha
F=pd.DataFrame(out);F.to_csv(O/'paths_summary.csv',index=False);pd.DataFrame(validation).to_csv(O/'independent_audit.csv',index=False);pd.DataFrame(rescue_log).to_csv(O/'rescue_budget_local.csv',index=False)
base=F[F.variant=='base'];alt=F[F.variant=='zero_lot_rescue'];Z=base.merge(alt,on=['sample','start','cash','scenario'],validate='one_to_one',suffixes=('_base','_rescue'));Z['delta_pct']=Z.pct_rescue-Z.pct_base;sum0=[]
for (sample,cash,sc),W in Z.groupby(['sample','cash','scenario']):
 delta=W.delta_pct;trigger=W[W.rescue_used_rescue>0];sum0.append(dict(sample=sample,cash=cash,scenario=sc,events=len(W),triggered=len(trigger),base_mean=W.pct_base.mean(),rescue_mean=W.pct_rescue.mean(),delta=delta.mean(),trigger_delta=trigger.delta_pct.mean(),trigger_wins=int((trigger.delta_pct>0).sum()),trigger_losses=int((trigger.delta_pct<0).sum()),base_dd=W.dd_base.min(),rescue_dd=W.dd_rescue.min(),base_first=W.first_base.mean(),rescue_first=W.first_rescue.mean(),trim_best_change=np.sort(delta)[:-1].mean() if len(delta)>1 else np.nan))
S=pd.DataFrame(sum0);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(F),events=len(cases)+1,source_sha=sha,independent_old='known old dates not blind; new event discovery, not validation',rule='only original first dip, all five zero lots, no refill or substitute; allocate exactly buffered floor to lexicographic max count within cap'),indent=2));print(S.to_string(index=False,float_format=lambda x:f'{x:.5f}'),flush=True)

