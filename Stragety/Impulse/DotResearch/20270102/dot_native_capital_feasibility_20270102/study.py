from pathlib import Path
import sys,types,hashlib,math,json
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_capital_feasibility_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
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
from paired_pool307 import Study,read,rank,quote
native=types.ModuleType('native312');raw=st.SOURCE.read_text(encoding='utf8');assert hashlib.sha256(raw.encode()).hexdigest()==st.DIGEST;exec(compile(raw,st.SOURCE.name,'exec'),native.__dict__)
desk,_=market(native);cases=[r for r in read('V312_rounds.csv') if r['history']=='full' and r['start']==r['first'] and r['cents']=='5000000'];assert len(cases)==41
A=np.load(R/'dot_ths_v312_late_round_20270102/material.npz');d=pd.DatetimeIndex(pd.to_datetime(A['dates']));C=list(map(str,A['codes']));m=types.SimpleNamespace(codes=C,days=d,close=A['close'],reference=A['reference'],amount=pd.DataFrame(A['amount']),bars=A['bars'],div=np.zeros(A['close'].shape),split=np.ones(A['close'].shape),sell_tax=np.full(len(d),.0005),pool='original');desk2=Study(m)
sig=json.loads((R/'dot_ths_v312_late_round_20270102/pretrade_signal.json').read_text());new=[dict(start='20261119',mode='dip',names=' '.join(sig['ranked_targets']))]
caps=[10000,15000,20000,25000,30000,40000,50000,60000,75000,100000]
rows=[];minima=[]
def run(desk,cases,sample):
 for case in cases:
  start=case['start'];i=desk.days.index(start);names=case['names'].split();mode=case['mode'];assert rank(desk.m,i)==(mode,names) or rank(desk.m,i)[0]==mode and rank(desk.m,i)[1][:5]==names
  m=desk.m;data={c:quote(m.bars[i,39,desk.index[c]],float(m.reference[i,desk.index[c]])) for c in names};s=dict(targets=names,exposure=.5 if mode=='dip' else 1.,refill=False)
  for p in [st.PLAN[0],st.PLAN[-1]]:
   floor,total=p.floors(data,names);actual={c:p.debit(100*st.ceiling(data[c],1)) for c in names};min_required=max(total/s['exposure'],4*max(floor.values()));valid=all(q['volume']>0 and not q['outside'] for q in data.values())
   minima.append(dict(sample=sample,start=start,mode=mode,scenario=p.name,valid=valid,capital_floor_all5=min_required,largest_lot=max(actual.values()),smallest_lot=min(actual.values()),sum_with_buffer=total))
   for nav in caps:
    a=dict(cash=nav,pos={});bud=st.allocation(s,a,data,names,p.floors);slots=sum(bud[c]>=actual[c]-1e-8 for c in names);can_submit=sum(bud[c]>=actual[c]-1e-8 and data[c]['volume']>0 and not data[c]['outside'] and int(data[c]['volume']*p.capacity)>=100 for c in names);q=sum(int(bud[c]/actual[c]) for c in names);maxslot=max(bud.values())/nav
    if valid and nav>=min_required-1e-8:assert slots==5
    rows.append(dict(sample=sample,start=start,mode=mode,scenario=p.name,capital=nav,valid=valid,slots=slots,submit_slots=can_submit,conservative_lots=q,max_slot_nav=maxslot,required5=min_required,available=nav*s['exposure']))
run(desk,cases,'historical');run(desk2,new,'new_discovery')
D=pd.DataFrame(rows);F=pd.DataFrame(minima);D.to_csv(O/'affordability_by_event.csv',index=False);F.to_csv(O/'floor_by_event.csv',index=False)
S=D.groupby(['sample','scenario','mode','capital']).agg(events=('start','size'),valid=('valid','sum'),zero=('slots',lambda x:(x==0).sum()),all5=('slots',lambda x:(x==5).sum()),all5_submit=('submit_slots',lambda x:(x==5).sum()),mean_slots=('slots','mean'),mean_possible_submit=('submit_slots','mean')).reset_index();S.to_csv(O/'summary.csv',index=False)
F.groupby(['sample','scenario','mode']).capital_floor_all5.agg(['count','min','median','max']).reset_index().to_csv(O/'capital_distribution.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(events=len(cases)+1,diagnostic_paths=len(D),definition='pretrade budget floor at minute 39, not actual fill or return; exact V314 actual costs and buffer, per-stock 25% max, no live orders',source_sha=hashlib.sha256((SRC/'stress_round314.py').read_bytes()).hexdigest()),indent=2))
print(pd.read_csv(O/'capital_distribution.csv').to_string(index=False));print(S[S.capital.isin([20000,30000,50000,75000,100000])].to_string(index=False),flush=True)

