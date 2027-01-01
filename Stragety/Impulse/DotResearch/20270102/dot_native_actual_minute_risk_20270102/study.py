from pathlib import Path
import sys,json,hashlib,time,types,math
from collections import defaultdict
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_actual_minute_risk_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
# Wait for recently launched exact-account variants to complete, at most 20 minutes; baseline remains available.
waitdirs=['dot_native_mode_isolation_20270102','dot_native_mode_unlock_20270102','dot_native_adaptive_trigger_20270102'];end=time.time()+1200
while time.time()<end and not all((R/n/'result.json').exists() for n in waitdirs):time.sleep(30)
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
from listing_core import release
import listing_core as lc
if (R/'dot_adaptive_trigger_listing_verified_20270102/issuer_proof.json').exists():lc.LISTINGS[('000625','2021-07-01')]=(4,'2021-07-01')
I=load('original',O);M=I.market;marks=I.marks;ix={c:j for j,c in enumerate(M.codes)};calendar=M.days.strftime('%Y-%m-%d').tolist();idx={d:j for j,d in enumerate(calendar)}
protocol=dict(method='reconstruct daily cash, receivable and inventory from existing exact historical minute fills and original raw bar marks; separately check actual fill price bounds, T+1 available shares, corporate action inventory and original modeled i+5 cash payment, day-end NAV/cash match. i+5 is existing simulator assumption, not independent issuer payment verification.',risk='minute close mark after actual simulated fills; day-end risk comparison, exact peak/trough, intraday adverse day tail, no claim of live slippage/guarantee',sources='original fixed historical minute data, native-account saved actual fills; no production code')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
roots=['dot_pulse_capital_replay_20270102','dot_native_horizon_risk_budget_20270102','dot_native_mode_isolation_20270102','dot_native_mode_unlock_20270102','dot_native_adaptive_trigger_20270102','dot_adaptive_trigger_listing_verified_20270102','dot_zero_lot_rescue_continuous_20270102','dot_v193_breadth_continuous_20270102']
accounts=[]
for root in roots:
 for path in sorted((R/root).glob('*')):
  if path.is_dir() and all((path/k).exists() for k in ['daily.csv','fills.csv','minutes.csv']):
   cap0=path.name.split('_')[0]
   if cap0.isdigit() and int(cap0) in [20000,30000,50000]:accounts.append((root,path,int(cap0)))
out=[];checks=[];state_rows=[]
for root,path,cap in accounts:
 name=root+'/'+path.name;Q=pd.read_csv(path/'daily.csv');N=pd.read_csv(path/'minutes.csv');F=pd.read_csv(path/'fills.csv',dtype={'code':str});assert Q.day.tolist()==N.day.tolist() and len(Q)==1353;fills={k:v for k,v in F.groupby('date',sort=False)};cash=float(cap);pos={};due={};locks={};days=[];grids=[];actionn=0;maxerr=0.;nfill=0;feecheck=0.;last_nav=float(cap);daymins=[];failed=False
 for t,(q,n) in enumerate(zip(Q.itertuples(),N.itertuples())):
  day=q.day;j=idx[day];locks={c:v for c,v in locks.items() if day<v[0]}
  for c,qty in list(pos.items()):
   k=ix[c];factor=float(M.split[j,k]);div=float(M.div[j,k])
   if div or factor!=1:
    actionn+=1
    if div:
     pay=calendar[j+5];due[pay]=due.get(pay,0.)+qty*div
    new=int(math.floor(qty*factor+1e-8))
    if factor!=1:
     day0,added=release(c,day,factor,qty,calendar);assert qty+added==new
     if day0>day:locks[c]=(day0,added)
    pos[c]=new
  cash+=due.pop(day,0.);free={c:v-locks.get(c,('',0))[1] for c,v in pos.items()};prepos=dict(pos);dayfee=0.;W=fills.get(day);tape=defaultdict(list)
  if W is not None:
   for f in W.itertuples():
    assert f.detail==f.minute+2 and f.start<=f.minute<=f.start+10;assert f.qty!=0 and f.code in ix;bar=M.bars[j,f.minute,ix[f.code]];assert bar[4]>0 and bar[2]-.011<=f.price<=bar[1]+.011,(name,day,f.code,f.price,bar);tape[f.minute].append(f)
  # Cash and position changes applied to each minute in chronological order; marks only ever held stocks.
  cc=np.zeros(241);cc[0]=cash;changes={c:np.zeros(241,dtype=np.int64) for c in pos}
  for c,v in pos.items():changes[c][0]=v
  for m in sorted(tape):
   for f in tape[m]:
    c=f.code;qty=int(f.qty);assert qty==f.qty
    if qty<0:
     assert free.get(c,0)>=-qty,(name,day,c,free,qty);free[c]+=qty
    pos[c]=pos.get(c,0)+qty;cash-=qty*f.price+f.fee;assert cash>=-1e-5 and pos[c]>=0
    if pos[c]==0:pos.pop(c)
    if c not in changes:changes[c]=np.zeros(241,dtype=np.int64)
    changes[c][m]+=qty;cc[m]-=qty*f.price+f.fee;dayfee+=f.fee;nfill+=1
  vector=np.cumsum(cc)+sum(due.values());assert abs(np.cumsum(cc)[-1]-cash)<1e-5
  for c,v in changes.items():
   held=v.cumsum();assert held.min()>=0 and held[-1]==pos.get(c,0);price=marks[c]['price'][j];assert np.isfinite(price[held>0]).all() and (price[held>0]>0).all();vector+=np.where(held>0,held*price,0.)
  err=max(abs(cash-q.cash),abs(vector[-1]-q.nav),abs(sum(due.values())-q.due),abs(dayfee-n.fees));maxerr=max(maxerr,err);assert err<1e-5,(name,day,err)
  grids.append(vector);days.append(day);daymins.append(dict(day=day,mode=n.mode,min_return=float(vector.min()/last_nav-1),max_return=float(vector.max()/last_nav-1),close_return=float(vector[-1]/last_nav-1)));last_nav=vector[-1]
 assert nfill==len(F);V=np.stack(grids);np.savez_compressed(O/(root+'_'+path.name+'_minute_local.npz'),dates=np.array(days),nav=V);D=pd.DataFrame(daymins);checks.append(dict(account=name,capital=cap,days=len(Q),fills=nfill,modeled_action_count=actionn,max_ledger_abs_error=maxerr))
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
  ii=np.flatnonzero(mask);start=cap if ii[0]==0 else float(Q.nav.iloc[ii[0]-1]);curve=np.r_[start,V[ii].reshape(-1)];peak=np.maximum.accumulate(curve);dd=curve/peak-1;trough=int(np.argmin(dd));pk=int(np.argmax(curve[:trough+1]));tag=lambda x:'period_start' if x==0 else str(Q.day.iloc[ii[(x-1)//241]])+' '+str((x-1)%241)
  daycurve=np.r_[start,Q.nav.iloc[ii].to_numpy()];daydd=(daycurve/np.maximum.accumulate(daycurve)-1).min();down=dd< -1e-12;maxunder=0;cur=0
  for y in down:cur=cur+1 if y else 0;maxunder=max(maxunder,cur)
  W=D.iloc[ii];tail=np.sort(W.min_return.to_numpy())[:max(1,int(np.ceil(len(W)*.05)))].mean();out.append(dict(account=name,capital=cap,period=per,days=len(ii),annual=(curve[-1]/curve[0])**(252/len(ii))-1,minute_dd=float(dd.min()),daily_dd=float(daydd),intraday_dd_extra=float(dd.min()-daydd),peak=tag(pk),trough=tag(trough),worst_daily_intramin=W.min_return.min(),tail5_intraday=tail,underwater_trading_minutes=maxunder))
 for mode,W in D.groupby('mode'):
  state_rows.append(dict(account=name,capital=cap,mode=mode,days=len(W),worst_intraday=W.min_return.min(),tail5=np.sort(W.min_return)[:max(1,int(np.ceil(len(W)*.05)))].mean(),mean_min=W.min_return.mean(),close_mean=W.close_return.mean()))
 pd.DataFrame(out).to_csv(O/'summary.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_audit.csv',index=False);pd.DataFrame(state_rows).to_csv(O/'state_risk.csv',index=False);print('minute risk',name,'fills',nfill,'audit',maxerr,flush=True)
S=pd.DataFrame(out);(O/'result.json').write_text(json.dumps(dict(accounts=len(accounts),verified=len(checks),all_fills=sum(x['fills'] for x in checks),days_per_account=1353,method=protocol['method']),indent=2));print(S[(S.period=='all')&S.account.str.contains('dot_pulse_capital_replay')].round(5).to_string(index=False),flush=True)

