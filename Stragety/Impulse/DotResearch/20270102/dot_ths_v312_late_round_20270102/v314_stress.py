from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,types,inspect,textwrap
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_v312_late_round_20270102';SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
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
from paired_pool307 import Study
from check_stress314 import audit
A=np.load(O/'material.npz');d=pd.DatetimeIndex(pd.to_datetime(A['dates']));C=list(map(str,A['codes']));m=types.SimpleNamespace(codes=C,days=d,close=A['close'],reference=A['reference'],amount=pd.DataFrame(A['amount']),bars=A['bars'],div=np.zeros(A['close'].shape),split=np.ones(A['close'].shape),sell_tax=np.full(len(d),.0005),pool='original')
desk=Study(m);marks={c:dict(price=m.bars[:,:,j,3],traded=m.bars[:,:,j,4]>0) for j,c in enumerate(C)}
sig=json.loads((O/'pretrade_signal.json').read_text());assert not sig['potential_actions'];names=sig['ranked_targets'];ref=dict(mode='dip',names=' '.join(names));source=SRC/'stress_round314.py';source_sha=hashlib.sha256(source.read_bytes()).hexdigest()
# Isolated replay accepts new actual end date. All original selection, budget, receipt, pressure and execution logic retained.
f=textwrap.dedent(inspect.getsource(st.replay));assert f.count('desk.days.index("20260728")')==1;f=f.replace('desk.days.index("20260728")','desk.days.index("20261231")');scope=st.__dict__.copy();exec(compile(f,'isolated_historical_end_boundary','exec'),scope);replay=scope['replay'];base=pd.read_csv(O/'v312_summary.csv').set_index('capital');out=[];aud=[]
for capital in [30000,50000]:
 row=dict(start='20261119',cents=str(capital*100),**ref)
 for policy in st.PLAN:
  r,tape=replay(desk,marks,row,policy);counts=audit(tape,r,ref,m,desk.days,desk.iso,desk.index)
  if policy.name=='base':
   assert r['settled'] and abs(r['net']-base.loc[capital,'net'])<1e-5 and abs(r['fees']-base.loc[capital,'fees'])<1e-5 and r['orders']==base.loc[capital,'orders'] and r['fills']==base.loc[capital,'fills']
  (O/f'stress_{capital}_{policy.name}_local.json').write_text(json.dumps(tape,ensure_ascii=False,indent=2),encoding='utf8');out.append(r);aud.append(dict(capital=capital,scenario=policy.name,**counts));print(capital,policy.name,'net',r['net'],'dd',r['dd'],'first',r['first'],'settled',r['settled'],flush=True)
assert hashlib.sha256(source.read_bytes()).hexdigest()==source_sha
pd.DataFrame(out).to_csv(O/'v314_summary.csv',index=False);pd.DataFrame(aud).to_csv(O/'v314_independent_audit.csv',index=False);(O/'v314_result.json').write_text(json.dumps(dict(paths=len(out),settled=sum(r['settled'] for r in out),source_sha=source_sha,changed_in_memory_only='historical end date',actual='new 2026-11-19 acute dip, all real minute inputs, exact V312 base reproduction'),indent=2))

