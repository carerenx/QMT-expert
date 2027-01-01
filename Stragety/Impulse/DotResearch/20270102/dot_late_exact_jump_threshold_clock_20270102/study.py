from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_late_exact_jump_threshold_clock_20270102';O.mkdir(exist_ok=True);M=R/'dot_ths_native_late_minute_20270102'
A=np.load(M/'native_bars.npz');codes=A['codes'];assert codes[0]=='510300';dates=pd.DatetimeIndex(pd.to_datetime(A['dates']));Z=A['bars'][:,:,0,:];obs=A['observed'][:,0];assert len(dates)==53 and obs.all() and (Z[:,30,4]>0).all()
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=ns['F']['510300'];q=F.reindex(dates)
assert np.max(abs(Z[:,-1,3]-q.close.to_numpy()))<.00051
adj10=Z[:,30,3]*q.adj.to_numpy()/q.close.to_numpy();r3=adj10/F.adj.shift(3).reindex(dates).to_numpy()-1;r10=adj10/F.adj.shift(10).reindex(dates).to_numpy()-1
initial={('cash',0)}|{('dip',k) for k in range(12)}|{('jump',k) for k in range(3)}
S={th:set(initial) for th in [.024,.025,.026,.027,.028]};rows=[]
for j,dt in enumerate(dates):
 for th,states in S.items():
  new=set();acts=set()
  for mode,left in states:
   if left>0:out=(mode,left-1);a='carry'
   elif r10[j]<-.04:out=('dip',11);a='dip'
   elif r3[j]>th:out=('jump',2);a='jump'
   else:out=('cash',0);a='cash'
   new.add(out);acts.add(a)
  rows.append(dict(date=str(dt.date()),threshold=th,r3=r3[j],r10=r10[j],raw_jump=bool(r3[j]>th and r10[j]>=-.04),possible_actions=' '.join(sorted(acts)),certain_jump=acts=={'jump'},possible_jump='jump' in acts,certain_dip=acts=={'dip'},unique_state=len(new)==1,state_labels=' '.join(f'{m}:{k}' for m,k in sorted(new))))
  S[th]=new
T=pd.DataFrame(rows);T.to_csv(O/'clock_aggregate.csv',index=False)
P=T.pivot(index='date',columns='threshold',values='possible_actions');sub=P[(P[.025]!=P[.026])];print('raw boundary',T[(T.threshold==.025)&(T.r3>.025)&(T.r3<=.026)].to_string(index=False),flush=True);print('action changes',sub.to_string(),flush=True);print(T.groupby('threshold')[['raw_jump','certain_jump','possible_jump','certain_dip','unique_state']].sum().to_string(),flush=True)
(O/'result.json').write_text(json.dumps(dict(dates=len(dates),raw_boundary=int(((r3>.025)&(r3<=.026)&(r10>=-.04)).sum()),clock_changes=len(sub),source_hash=hashlib.sha256((M/'native_bars.npz').read_bytes()).hexdigest(),counts=T.groupby('threshold')[['raw_jump','certain_jump','possible_jump','certain_dip','unique_state']].sum().to_dict('index')),indent=2))

