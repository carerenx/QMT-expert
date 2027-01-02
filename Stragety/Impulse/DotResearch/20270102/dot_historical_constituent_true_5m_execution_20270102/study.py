from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_historical_constituent_true_5m_execution_20270102';O.mkdir(exist_ok=True);P=R/'dot_historical_constituent_true_5m_source_20270102';A0=R/'dot_historical_constituent_true_5m_audit_20270102';AC=R/'dot_historical_constituent_action_audit_20270102'
protocol=dict(scope='historical actual five-minute source frozen dynamic mainboard HS300/ZZ500 target pools on all verified 2020/old/late pulse dates; actual 5m signal clock proxy (old native event time exact1m already known, source 5m rank), original 12/3 hold and t+3 confirmation refill. Per-event isolated 3/5w normal/joint conservative integer actual bar fill, no synthetic minute, no live connection. Exclude entire group path on source irregular active-day coverage, report all. Freeze strict member freshness before future raw quotes (report259); primary only 48 strict events, lagged source diagnostic separate. Unknown held corporate entitlement blocks path, not fabricated. Verified issuer gross cash, split actual holder ratio, payment next actual session, 20% short hold cash tax, nominal bonus tax if applicable, actual transfer listing lock. Separate raw reference cash and virtual split if needed.',sizing='base, narrow half (prior full market 5d breadth >20%), uniform half, narrow lot-residual half, uniform residual half. Same five targets, no ranking/clock changed. State index selection pre-frozen: dip lower constituent prior5 breadth; jump higher prior20, fixed HS300/ZZ500 and mean-two-reset-pools control. Original 2020/old/late true5m baseline independent, same date/capital/pressure. Two-pool mean is normalized comparison across separate accounts, not same 3/5w combined account. Date-level statistics, trim best3, 60-session block; no promotion without evidence.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
meta=json.loads((A0/'result.json').read_text());T=pd.read_csv(P/'frozen_targets.csv');M=pd.read_csv(A0/'matrix_manifest.csv');assert len(T)==len(M);plans=T.merge(M,on=['date','group'],validate='one_to_one');F=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');calendar=F[F.excluded_group==-1].date.tolist();globaldi={d:j for j,d in enumerate(calendar)}
proof=json.loads((AC/'issuer_proof.json').read_text(encoding='utf-8-sig'));action={(x['code'],x['ex']):x for x in proof};assert len(action)==len(proof)
(O/'issuer_proof_snapshot.json').write_text(json.dumps(proof,indent=2));breadth=dict(zip(T.date,T.prior_b5));policy='base';grid=np.r_[575:691:5,785:901:5];orders=[];daily=[];results=[];issues=[];checks=[];skipped=[]
s=(R/'dot_native_late_5m_breadth_budget_20270102/generated.py').read_text(encoding='utf8');s=s[s.index('def fee('):s.index('for e in plans.itertuples():')]
s=s.replace("date=ev.date,","date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,")
s=s.replace('corp=0;blocked=False','corp=0;locked={};blocked=False')
a=s.index('  for q,k in enumerate(idx):');b=s.index('  if blocked:break',a)
s=s[:a]+"""  locked={q:x for q,x in locked.items() if day<x[0]}
  for q,k in enumerate(idx):
   if qty[q]<=0 or j==start:continue
   c=C[k];x=action.get((c,day));before=int(qty[q])
   if x is not None:
    gross=float(x.get('gross',0.));split=float(x.get('split',1.));virtual=float(x.get('virtual',gross));vsplit=float(x.get('virtual_split',split));net=before*(gross*.8-float(x.get('bonus_tax',0.)));corp+=1
    if abs((price[j-1,k]-virtual)/vsplit-ref[j,k])>.0051:
     issues.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,capital=capital,scenario=label,policy=policy,day=day,code=c,reason='proof_reference_conflict',prior=price[j-1,k],reference=ref[j,k]));blocked=True;continue
    if net:
     if x.get('payment') not in globaldi:issues.append(dict(date=ev.date,group=ev.group,capital=capital,scenario=label,policy=policy,day=day,code=c,reason='unknown_payment'));blocked=True;continue
     pay=calendar[min(globaldi[x['payment']]+1,len(calendar)-1)];due[pay]=due.get(pay,0.)+net
    if split!=1:
     extra0=before*(split-1);extra=int(round(extra0));listed=x.get('listing')
     if not listed or listed not in globaldi or abs(extra-extra0)>1e-6:
      issues.append(dict(date=ev.date,group=ev.group,capital=capital,scenario=label,policy=policy,day=day,code=c,reason='unknown_listing_or_rounding'));blocked=True;continue
     qty[q]+=extra
     if listed>day:locked[q]=(listed,extra)
   elif np.isfinite(ref[j,k]) and np.isfinite(price[j-1,k]) and abs(ref[j,k]-price[j-1,k])>.0051:
    issues.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,capital=capital,scenario=label,policy=policy,day=day,code=c,prior=price[j-1,k],reference=ref[j,k],reason='unverified_entitlement'));blocked=True
  opening_available=qty.copy()
  for q,x in locked.items():opening_available[q]-=x[1]
"""+s[b:]
s=s.replace("if side<0 and qty[q]<=0:continue","if side<0 and opening_available[q]<=0:continue").replace("or st[j,k] or not np.isfinite","or (side>0 and st[j,k]) or not np.isfinite")
s=s.replace("ref[j,k]*.905","ref[j,k]*(.955 if st[j,k] else .905)")
s=s.replace("n=int(qty[q]) if qty[q]<=maxq else min(int(qty[q]),maxq//100*100)","n=int(qty[q]) if qty[q]<=maxq and qty[q]==opening_available[q] else min(int(opening_available[q])//100*100,maxq//100*100)")
(O/'executor_generated.py').write_text(s,encoding='utf8');exec(compile(s,'true_dynamic_stock_5m','exec'),globals())
for ev in plans.itertuples():
 if not ev.clean:
  skipped.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,reason='source_active_day_quality'));continue
 m=A0/'matrices'/ev.file;assert hashlib.sha256(m.read_bytes()).hexdigest()==ev.sha;A=np.load(m);days=A['dates'].tolist();C=A['codes'].tolist();bars=A['bars'];obs=A['observed'];qual=A['quality'];price=A['price'];ref=A['reference'];active=A['active'];st=A['st'];ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(days)};E=np.cumprod(price[:,0]/ref[:,0])
 for cap in [30000,50000]:
  for sc in ['normal','joint']:
   for policy in ['base','half_narrow','all_half','residual_narrow','all_residual_half']:results.append(run(ev,cap,sc))
 if len(results)%200==0:print('execution paths',len(results),'issues',len(issues),flush=True)
for nm,ll in [('summary',results),('orders_local',orders),('daily_local',daily),('issues',issues),('ledger_checks',checks),('skipped',skipped)]:pd.DataFrame(ll).to_csv(O/(nm+'.csv'),index=False)
D=pd.DataFrame(results);K=['date','mode','capital','scenario'];base=D[D.policy=='base'].copy();B=[]
for co,src in [('2020_extra','dot_2020_original_true_5m_pulse_calibration_20270102'),('old_exact','dot_native_old_true_5m_calibration_20270102'),('late_5m','dot_native_late_true_5m_rounds_20270102')]:
 Q=pd.read_csv(R/src/'summary.csv');Q['cohort']=co;B.append(Q[K+['cohort','ret','marked_dd','settled','firstseats']])
B=pd.concat(B);assert B.settled.all() and not B.duplicated(K).any()
# Complete same-date two-pool and original baseline intersection.
P1=base[base.settled].pivot(index=K,columns='group',values=['ret','marked_dd','firstseats']).dropna();P1.columns=['_'.join(x) for x in P1.columns];P1=P1.reset_index().merge(B,on=K,validate='one_to_one');P1=P1.merge(T[['date','state_pool','prior_b5']].drop_duplicates(),on='date',validate='many_to_one');P1=P1.merge(plans[['date','fresh']].drop_duplicates(),on='date',validate='many_to_one');P1['state']=np.where(P1.state_pool=='hs300',P1.ret_hs300,P1.ret_zz500);P1['equal']=(P1.ret_hs300+P1.ret_zz500)/2;P1['original']=P1.ret;P1['state_dd']=np.where(P1.state_pool=='hs300',P1.marked_dd_hs300,P1.marked_dd_zz500);P1.to_csv(O/'paired_index.csv',index=False)
out=[];boots=[]
for (mode,cap,sc),W in P1.groupby(['mode','capital','scenario']):
 for pe,Q in [('all_observed',W),('strict_fresh',W[W.fresh]),('stale',W[~W.fresh])]+[(co,W[(W.cohort==co)&W.fresh]) for co in W.cohort.unique()]:
  if Q.empty:continue
  for g in ['state','equal','ret_hs300','ret_zz500','original']:
   z=Q[g]-Q.original;a=Q[g]-Q.equal;n=len(Q);out.append(dict(mode=mode,capital=cap,scenario=sc,period=pe,policy=g,dates=n,net=Q[g].mean(),base=Q.original.mean(),delta=z.mean(),alpha_equal=a.mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,equal_trim3=np.sort(a)[:-3].mean() if n>3 else np.nan))
  if len(Q)>=5:
   for b0 in ['original','equal']:
    z=(Q.state-Q[b0]).to_numpy();j=np.array([globaldi[d] for d in Q.date]);a=pd.DataFrame(dict(j=j,z=z)).groupby(j//60).z.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(a),(5000,len(a)));v=a[ix].sum(1);x=v[:,0]/v[:,1];boots.append(dict(mode=mode,capital=cap,scenario=sc,period=pe,comparison='state-'+b0,dates=len(z),delta=z.mean(),lo=np.quantile(x,.025),hi=np.quantile(x,.975)))
pd.DataFrame(out).to_csv(O/'index_summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False)
# Same-group sizing comparison, all five policies on identical settled path intersection.
K0=K+['group','cohort','fresh'];W=D.pivot(index=K0,columns='policy',values=['ret','marked_dd','firstseats','settled']).dropna();W=W[W.settled.all(axis=1)]
out=[];pr=[]
for p in ['half_narrow','all_half','residual_narrow','all_residual_half']:
 Q=pd.DataFrame(dict(base=W['ret','base'],candidate=W['ret',p],delta=W['ret',p]-W['ret','base'],dd_delta=W['marked_dd',p]-W['marked_dd','base'],first=W['firstseats',p],base_first=W['firstseats','base'])).reset_index();Q['policy']=p;Q['broad']=Q.date.map(breadth)<=.2;pr.append(Q)
Z=pd.concat(pr);Z.to_csv(O/'paired_budget.csv',index=False)
for (mode,cap,sc,po),W in Z.groupby(['mode','capital','scenario','policy']):
 for pe,Q in [('all_observed',W),('strict_fresh',W[W.fresh]),('stale',W[~W.fresh])]+[(co,W[(W.cohort==co)&W.fresh]) for co in W.cohort.unique()]:
  for scope,V in [('all',Q),('broad',Q[Q.broad]),('narrow',Q[~Q.broad])]:
   if V.empty:continue
   Z0=V.groupby('date')[['base','candidate','delta','dd_delta','first','base_first']].mean();z=Z0.delta.to_numpy();out.append(dict(mode=mode,capital=cap,scenario=sc,period=pe,scope=scope,policy=po,dates=len(Z0),groups=len(V),base=Z0.base.mean(),candidate=Z0.candidate.mean(),delta=z.mean(),dd_delta=Z0.dd_delta.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,first=Z0['first'].mean(),base_first=Z0.base_first.mean()))
S=pd.DataFrame(out);S.to_csv(O/'budget_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(D),settled=int(D.settled.sum()),fills=len(orders),issues=len(issues),source_skipped_groups=len(skipped),strict_index_dates=P1[P1.fresh].date.nunique(),source_sha=meta['matrix_manifest_sha'],issuer_proof_sha=hashlib.sha256((O/'issuer_proof_snapshot.json').read_bytes()).hexdigest()),indent=2));print(pd.read_csv(O/'index_summary.csv').query("capital==50000 and scenario=='joint' and period=='strict_fresh'").round(5).to_string(index=False),flush=True);print(S.query("capital==50000 and scenario=='joint' and mode=='dip' and period=='strict_fresh' and scope=='narrow'").round(5).to_string(index=False),flush=True);print(pd.DataFrame(issues).drop_duplicates(['code','day','reason']).to_string(index=False) if issues else 'all entitlements settled',flush=True)

