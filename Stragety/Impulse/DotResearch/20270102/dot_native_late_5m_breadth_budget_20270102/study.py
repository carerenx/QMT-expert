from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_late_5m_breadth_budget_20270102';O.mkdir(exist_ok=True);P=R/'dot_native_late_true_5m_rounds_20270102'
s=(P/'study.py').read_text(encoding='utf-8-sig').replace("O=R/'dot_native_late_true_5m_rounds_20270102'","O=R/'dot_native_late_5m_breadth_budget_20270102'")
# Source evidence preceding original 10am decision; 11/19 broad prior known used for older mechanism, two Oct narrow dates actually new.
a=s.index('orders=[];daily=[];results=[]')
s=s[:a]+"""B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].reset_index(drop=True);bd={d:j for j,d in enumerate(B.date)};breadth={d:float(B.iloc[bd[d]-1].b5) for d in plans.date};policy='base'
(O/'breadth_prior.csv').write_text(pd.DataFrame([dict(date=d,prior_b5=b,broad=b<=.2) for d,b in breadth.items()]).to_csv(index=False))
"""+s[a:]
a=s.index('def run(ev,capital,label):')
s=s[:a]+"""def factor(ev):
 if ev.mode!='dip' or policy=='base':return 1.
 if policy in ['all_half','all_residual_half']:return .5
 return 1. if breadth[ev.date]<=.2 else .5
def allocated(old,j,idx,ev,drag):
 fac=factor(ev);old=np.asarray(old,float)
 if fac==1:return old.copy()
 if 'residual' not in policy:return old*fac
 need=[];floor=[]
 for q,k in enumerate(idx):
  b=bars[j,5,k];p=math.floor(min(b[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100 if qual[j,k] and np.isfinite(b[3]) and b[4]>0 else np.inf
  cost=p*100+fee(p*100,1,drag) if np.isfinite(p) else np.inf;need.append(cost)
  floor.append(min(old[q],math.ceil(cost*102+1e-6)/100) if np.isfinite(cost) and old[q]+1e-8>=cost else 0.)
 f=np.array(floor);new=f+(old-f)*fac;need=np.array(need);assert (new<=old+1e-8).all() and ((old+1e-8>=need)==(new+1e-8>=need)).all()
 return new
"""+s[a:]
s=s.replace("bud=np.full(5,capital*(.5 if ev.mode=='dip' else 1)/5)","bud=allocated(np.full(5,capital*(.5 if ev.mode=='dip' else 1)/5),start,idx,ev,drag)")
s=s.replace("bud=gap*min(1.,cash/gap.sum()) if gap.sum()>0 else gap","bud=allocated(gap*min(1.,cash/gap.sum()) if gap.sum()>0 else gap,j,idx,ev,drag)")
# Include policy on every account and audit row.
s=s.replace("scenario=label,","scenario=label,policy=policy,")
s=s.replace("for sc in ['normal','joint']:results.append(run(e,c,sc))","for sc in ['normal','joint']:\n   for policy in ['base','half_narrow','all_half','residual_narrow','all_residual_half']:results.append(run(e,c,sc))")
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'frozen_5m_breadth_budget','exec'),globals())
# Record protocol after base writer; candidate rules from days before seeing these two new narrow outcomes, explicit reuse of Nov19.
(O/'protocol.json').write_text(json.dumps(dict(scope='new real 5m four events, same original ranked seats/actual bars/hold and confirmed issuer dividends. Compare earlier fixed rule broad prior5 breadth<=20% full, otherwise half budget; uniform same risk control 0.5 all dips; residual variants preserve each formerly affordable one-lot cost and scale only surplus, same rule at refill. For jump all identical. Two Oct narrow events are new alternate-granularity validation, Nov19 broad data already used when developing candidate; not count as fresh for sizing.',note='Same 5m executor calibrated via original41 earlier events; no 1m substitution or actual trade. Results small-sample; lower loss from smaller exposure not necessarily better alpha.'),indent=2))
D=pd.DataFrame(results);K=['date','mode','capital','scenario'];A0=D[D.policy=='base'].set_index(K);old=pd.read_csv(R/'dot_native_late_true_5m_rounds_20270102/summary.csv').set_index(K);assert np.max(abs(A0.ret-old.ret))<1e-10
out=[]
for po in ['half_narrow','all_half','residual_narrow','all_residual_half']:
 T=D[D.policy==po].set_index(K);assert A0.index.equals(T.index);Q=pd.DataFrame(dict(base=A0.ret,candidate=T.ret,delta=T.ret-A0.ret,base_dd=A0.marked_dd,candidate_dd=T.marked_dd,first_seats=T.firstseats,base_first=A0.firstseats)).reset_index();Q['policy']=po;Q['prior_b5']=Q.date.map(breadth);Q['broad']=Q.prior_b5<=.2;out.append(Q)
pd.concat(out).to_csv(O/'paired.csv',index=False);print(pd.concat(out).query("capital==50000 and mode=='dip'").round(5).to_string(index=False),flush=True)

