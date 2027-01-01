from pathlib import Path
import sys,json,hashlib,tempfile
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_capital_replay_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse'
sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
names=['paired_replay_core.py','paper_session_core.py','rematch_core.py','order_journal.py','order_guard.py','recovery_checkpoint.py','listing_core.py','omission_core.py','selection_core.py','capital_core.py','main_data.py']
hashes={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
# Isolated research process: the repository's optional numba decorator is used only as a speed optimization.
# Do not install packages or modify user environment. Pure Python definitions are retained.
# Exact 50k original daily NAV equivalence is required before any new capital result is accepted.
try:
 import numba
except ModuleNotFoundError:
 import types
 mod=types.ModuleType('numba')
 def njit(*args,**kwargs):
  if len(args)==1 and callable(args[0]) and not kwargs:return args[0]
  return lambda f:f
 mod.njit=njit;sys.modules['numba']=mod
 print('optional speed decorator unavailable; pure Python fallback, exact native reproduction required',flush=True)
# Compatibility adapter for pandas with pyarrow26: old extension type has already been removed.
# This never changes values or parquet data; native 50k equivalence is still mandatory.
import pyarrow as pa
_unregister=pa.unregister_extension_type
def _safe_unregister(name):
 try:return _unregister(name)
 except pa.ArrowKeyError:
  if name!='arrow.py_extension_type':raise
pa.unregister_extension_type=_safe_unregister
from omission_core import load
from paired_replay_core import simulate
M=load('original',O).market;reference=pd.read_csv(R/'v193/original/strict/daily.csv')
assert len(reference)==1353
results=[]
for capital in [50000,30000,20000]:
 d=O/str(capital);d.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory(dir=d) as tmp:
  p=Path(tmp).resolve();assert p.is_relative_to(d.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
 for k,v in frames.items():v.to_csv(d/(k+'.csv'),index=False)
 Q=frames['daily'];assert Q.day.tolist()==reference.day.tolist() and len(Q)==1353
 if capital==50000:
  err=float(np.max(np.abs(Q.nav-reference.nav)));assert err<=1e-6,err
  (O/'native_compare.json').write_text(json.dumps(dict(days=len(Q),max_abs_nav_difference=err,original_end=float(reference.nav.iloc[-1]),replay_end=float(Q.nav.iloc[-1]),reference_sha=hashlib.sha256((R/'v193/original/strict/daily.csv').read_bytes()).hexdigest()),indent=2))
 ret=Q.nav.pct_change();ret.iloc[0]=Q.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
  z=np.r_[1,np.cumprod(1+ret[mask])];results.append(dict(capital=capital,period=per,days=int(mask.sum()),total=z[-1]-1,annual=z[-1]**(252/int(mask.sum()))-1,dd=(z/np.maximum.accumulate(z)-1).min(),cash=(Q.cash[mask]/Q.nav[mask]).mean(),stranded=int(Q.stranded[mask].sum())))
 print(capital,'replayed',len(Q),Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
(O/'engine_hashes.json').write_text(json.dumps(hashes,indent=2));pd.DataFrame(results).to_csv(O/'summary.csv',index=False);print(pd.DataFrame(results).to_string(index=False))
