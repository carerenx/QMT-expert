from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,types,inspect,textwrap,itertools,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dip_diverse_late_20270102';SRC=R.parent.parent/'Stragety'/'Impulse';RANK=R/'dot_ths_external_late_rank_20270102';U=R/'dot_ths_late_daily_reference_20270102'
sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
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
import stress_round314 as st
from paired_pool307 import Study,rank,quote
from check_stress314 import audit
freeze=O/'frozen_targets_local.json';fr=json.loads(freeze.read_text());fs=hashlib.sha256(freeze.read_bytes()).hexdigest();assert fs==json.loads((O/'protocol.json').read_text())['frozen_rank_sha'] and len(fr)==7
R0=pd.read_csv(RANK/'ranks_local.csv',dtype={'code':str});assert len(R0)==972;source0=json.loads((O/'source_result.json').read_text());assert source0['frozen_sha']==fs and source0['verified']==1085 and source0['actions']==0
D=json.loads((U/'source_manifest.json').read_text());days=pd.DatetimeIndex(pd.to_datetime([x['date'] for x in D]));start=days.get_loc(pd.Timestamp('2026-11-19'));assert start>=20
daily=[]
for z in D:
 p=U/'raw'/(z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];daily.append(pd.read_csv(p,dtype={'code':str,'tradestatus':str}).set_index('code'))
A=np.load(R/'dot_ths_v312_late_round_20270102/material.npz');assert list(A['dates'])==list(days.strftime('%Y-%m-%d'));base0=pd.read_csv(R/'dot_ths_external_late_replay_20270102/paths_summary.csv');base0=base0[base0.variant=='base'].set_index(['group','cash','scenario']);man={x['code']:x for x in json.loads((O/'source_manifest.json').read_text())}
original=st.allocation;native_src=SRC/'stress_round314.py';native_sha=hashlib.sha256(native_src.read_bytes()).hexdigest();fn=textwrap.dedent(inspect.getsource(st.replay));assert fn.count('desk.days.index("20260728")')==1;fn=fn.replace('desk.days.index("20260728")','desk.days.index("20261231")');assert fn.count('ranked[0] == mode and ranked[1][:5] == names')==1;fn=fn.replace('ranked[0] == mode and ranked[1][:5] == names','ranked[0] == mode and ranked[1][:5] == frozen_base_names and names == frozen_diverse_names');scope=st.__dict__.copy();exec(compile(fn,'new_actual_end_only','exec'),scope);replay=scope['replay'];rescue_log=[]
def rescue(s,account,data,names,reserve_fn=None):
 old=original(s,account,data,names,reserve_fn)
 if s['day']!='20261119' or s['mode']!='dip' or s['refill'] or s['opening'] or len(names)!=5 or reserve_fn is None:return old
 if any(data[c]['volume']<=0 or data[c]['outside'] for c in names):return old
 p=reserve_fn.__self__;nav=account['cash'];available=nav*s['exposure'];priority=[c for c in s['targets'] if c in names];assert len(priority)==5 and s['exposure']==.5
 actual={c:p.debit(100*st.ceiling(data[c],1)) for c in names};floors=reserve_fn(data,names)[0]
 if not all(old[c]+1e-8<actual[c] for c in names) or sum(floors.values())<=available+1e-8:return old
 eligible=[c for c in priority if floors[c]<=.25*nav+1e-8];chosen=None
 for k in range(len(eligible),0,-1):
  opts=[x for x in itertools.combinations(eligible,k) if sum(floors[c] for c in x)<=available+1e-8]
  if opts:chosen=opts[0];break
 if not chosen:return old
 a=dict.fromkeys(names,0.);a.update({c:floors[c] for c in chosen});assert sum(a.values())<=available+1e-6 and max(a.values())<=nav*.25+1e-6;rescue_log.append(dict(group=group,capital=nav,scenario=p.name,chosen=len(chosen),budget=sum(a.values()),available=available));return a
results=[];checks=[];issues=[];qual=[]
for g in fr:
 group=g['group'];names=g['diverse'];base_names=g['base'];scope['frozen_base_names']=base_names;scope['frozen_diverse_names']=names;sub=R0[R0.group==group].copy().sort_values('code');codes=['510300']+sub.code.tolist();n=len(codes);symbols=[('sh.' if c.startswith('6') else 'sz.')+c for c in codes[1:]];idx={c:k for k,c in enumerate(codes)}
 close=np.full((len(days),n),np.nan);ref=close.copy();amt=close.copy();bars=np.full((len(days),241,n,6),np.nan);close[:,0]=A['close'][:,0];ref[:,0]=A['reference'][:,0];amt[:,0]=A['amount'][:,0];bars[:,:,0,:]=A['bars'][:,:,0,:]
 for j,D0 in enumerate(daily):
  Q=D0.reindex(symbols);close[j,1:]=pd.to_numeric(Q.close,errors='coerce');ref[j,1:]=pd.to_numeric(Q.preclose,errors='coerce');a=pd.to_numeric(Q.amount,errors='coerce').to_numpy();susp=Q.tradestatus.to_numpy()=='0';a=np.where(susp&~np.isfinite(a),0.,a);amt[j,1:]=a
 # Only used observed actual close and volume at 10:00 for unselected names. Other minute fields remain unknown.
 for z in sub[sub.reason=='ok'].itertuples():bars[start,30,idx[z.code],3]=z.ten;bars[start,30,idx[z.code],4]=z.volume
 for c in names:
  p=O/'raw'/(c+'.json');old=R/'dot_ths_external_late_replay_20270102/raw'/(c+'.json');p=p if p.exists() else old if old.exists() else R/'dot_ths_native_late_minute_20270102/raw'/(c+'.json');bb=p.read_bytes();assert hashlib.sha256(bb).hexdigest()==man[c]['sha256'];T=pd.DataFrame(json.loads(bb)['data']['quote_data'][0]['value'],columns=['time','open','high','low','close','volume','amount']);T['time']=pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);T=T[T.time.dt.normalize().isin(days[start:])];ts=pd.DatetimeIndex(T.time);assert ts.equals(days[start:].repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)-start),unit='m'));x=T[['open','high','low','close','volume','amount']].to_numpy(float).reshape(len(days)-start,241,6);k=idx[c];assert abs(bars[start,30,k,3]-x[0,30,3])<1e-10 and bars[start,30,k,4]==x[0,30,4]
  bars[start:,:,k,:]=x;assert np.max(abs(x[:,-1,3]-close[start:,k]))<.0051;assert np.max(abs(ref[start+1:,k]-close[start:-1,k]))<1e-5
 m=types.SimpleNamespace(codes=codes,days=days,close=close,reference=ref,amount=pd.DataFrame(amt),bars=bars,div=np.zeros(close.shape),split=np.ones(close.shape),sell_tax=np.full(len(days),.0005),pool=group);desk=Study(m);rk=rank(m,start);assert rk[0]=='dip' and rk[1][:5]==base_names and len(rk[1])==int(sub.rank_status.eq('eligible').sum())
 # Test all actual price ranking boundaries and first order affordability, no synthetic quotes.
 data={c:quote(m.bars[start,39,idx[c]],float(ref[start,idx[c]])) for c in names};floor,total=st.PLAN[0].floors(data,names);mincap=max(2*total,4*max(floor.values()));qual.append(dict(group=group,eligible=len(rk[1]),rank_frozen=True,minimum5_capital=mincap,all_actual=True))
 marks={c:dict(price=bars[:,:,k,3],traded=bars[:,:,k,4]>0) for c,k in idx.items()}
 for capital in [30000,50000]:
  cache={}
  row=dict(start='20261119',mode='dip',names=' '.join(names),cents=str(capital*100))
  for variant,policies in [('diverse',st.PLAN)]:
   st.allocation=original
   for policy in policies:
    n0=len(rescue_log)
    try:
     r,tape=replay(desk,marks,row,policy);counts=audit(tape,r,row,m,desk.days,desk.iso,desk.index)
     r.update(group=group,variant=variant,rescue_used=len(rescue_log)-n0,valid=True)
     if set(names)==set(base_names):
      q=base0.loc[(group,capital,policy.name)];assert abs(r['net']-q.net)<1e-5 and abs(r['fees']-q.fees)<1e-5 and abs(r['dd']-q.dd)<1e-6 and r['orders']==q.orders
     results.append(r);checks.append(dict(group=group,capital=capital,scenario=policy.name,variant=variant,**counts))
    except (ValueError,AssertionError) as ex:
     issues.append(dict(group=group,capital=capital,scenario=policy.name,variant=variant,error=type(ex).__name__+': '+str(ex)));results.append(dict(group=group,cash=capital,scenario=policy.name,variant=variant,valid=False,rescue_used=len(rescue_log)-n0))
 print(group,'rank',len(rk[1]),'floor',mincap,'paths',len(results),'issues',len(issues),flush=True)
 pd.DataFrame(results).to_csv(O/'paths_summary.csv',index=False);pd.DataFrame(checks).to_csv(O/'independent_audit.csv',index=False)
st.allocation=original;assert hashlib.sha256(native_src.read_bytes()).hexdigest()==native_sha
F=pd.DataFrame(results);pd.DataFrame(qual).to_csv(O/'rank_budget_aggregate.csv',index=False);pd.DataFrame(issues,columns=['group','capital','scenario','variant','error']).to_csv(O/'issues.csv',index=False);pd.DataFrame(rescue_log,columns=['group','capital','scenario','chosen','budget','available']).to_csv(O/'rescue_log.csv',index=False)
S=F[F.valid].groupby(['cash','scenario','variant']).agg(groups=('group','size'),settled=('settled','sum'),mean_pct=('pct','mean'),min_pct=('pct','min'),max_pct=('pct','max'),losses=('pct',lambda x:(x<0).sum()),mean_dd=('dd','mean'),mean_first=('first','mean'),zero=('first',lambda x:(x==0).sum()),rescues=('rescue_used','sum')).reset_index();S.to_csv(O/'summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(groups=7,one_independent_time_event=True,paths=len(F),valid=int(F.valid.sum()),invalid=len(issues),settled=int(F.settled.fillna(0).sum()),audited_fills=sum(x['fills'] for x in checks),source_sha=native_sha,frozen_rank_sha=fs),indent=2));print(S[S.scenario.isin(['base','joint'])].round(5).to_string(index=False));print(pd.DataFrame(issues).to_string(index=False),flush=True)

