from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_constituent_2w_affordability_fallback_20270102'/'dynamic_local';O.mkdir(exist_ok=True);P=R/'dot_historical_constituent_true_5m_source_20270102';A0=R/'dot_historical_constituent_true_5m_audit_20270102';AC=R/'dot_historical_constituent_action_audit_20270102'
protocol=dict(scope='historical actual five-minute source frozen dynamic mainboard HS300/ZZ500 target pools on all verified 2020/old/late pulse dates; actual 5m signal clock proxy (old native event time exact1m already known, source 5m rank), original 12/3 hold and t+3 confirmation refill. Per-event isolated 3/5w normal/joint conservative integer actual bar fill, no synthetic minute, no live connection. Exclude entire group path on source irregular active-day coverage, report all. Freeze strict member freshness before future raw quotes (report259); primary only 48 strict events, lagged source diagnostic separate. Unknown held corporate entitlement blocks path, not fabricated. Verified issuer gross cash, split actual holder ratio, payment next actual session, 20% short hold cash tax, nominal bonus tax if applicable, actual transfer listing lock. Separate raw reference cash and virtual split if needed.',sizing='base, narrow half (prior full market 5d breadth >20%), uniform half, narrow lot-residual half, uniform residual half. Same five targets, no ranking/clock changed. State index selection pre-frozen: dip lower constituent prior5 breadth; jump higher prior20, fixed HS300/ZZ500 and mean-two-reset-pools control. Original 2020/old/late true5m baseline independent, same date/capital/pressure. Two-pool mean is normalized comparison across separate accounts, not same 3/5w combined account. Date-level statistics, trim best3, 60-session block; no promotion without evidence.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
meta=json.loads((A0/'result.json').read_text());T=pd.read_csv(P/'frozen_targets.csv');M=pd.read_csv(A0/'matrix_manifest.csv');assert len(T)==len(M);plans=T.merge(M,on=['date','group'],validate='one_to_one');plans=plans.merge(pd.DataFrame([('2020-02-07', 'hs300'), ('2020-07-20', 'zz500'), ('2020-09-11', 'zz500'), ('2025-11-24', 'zz500'), ('2026-10-27', 'zz500')],columns=['date','group']),on=['date','group'],validate='one_to_one');assert len(plans)==5;F=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');calendar=F[F.excluded_group==-1].date.tolist();globaldi={d:j for j,d in enumerate(calendar)}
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
 for cap in [20000,30000,50000]:
  for sc in ['normal','joint']:
   for policy in ['base']:results.append(run(ev,cap,sc))
 if len(results)%200==0:print('execution paths',len(results),'issues',len(issues),flush=True)
for nm,ll in [('summary',results),('orders_local',orders),('daily_local',daily),('issues',issues),('ledger_checks',checks),('skipped',skipped)]:pd.DataFrame(ll).to_csv(O/(nm+'.csv'),index=False)
