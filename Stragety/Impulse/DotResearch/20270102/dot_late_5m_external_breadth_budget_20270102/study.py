from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_late_5m_external_breadth_budget_20270102';O.mkdir(exist_ok=True);P=R/'dot_late_5m_external_narrow_audit_20270102';S=R/'dot_late_5m_external_narrow_source_20270102'
protocol=dict(scope='three genuinely new earlier late-2026 actual 5m time events, six disjoint historical fixed stock pools: 9/22 jump, 10/9+10/27 narrow dips. Actual 90 target seats frozen before future bars, current non-ST and true daily prior20 rank/5m eligibility. Compare original actual 5m full initial dip/jump, prior b5 narrow half, uniform half, reserve one-lot surplus narrow or uniform half; same cap 3/5w, normal/joint, same true bar price/volume/fee and 3/12d hold from report236. No original 1m fill substitution.',issuer='all three indicated date/action proof below. Short holding conservative 20% cash dividend tax, actual payment next trading session for modeled availability; no bonus shares. Actual exchange virtual reference separate from gross investor cash. Unknown entitlement blocks.',objective='cross-pool same-time evidence, date-level aggregation not 18 independent time samples. Two narrow dates unknown before new 5m source, but mechanism prior historically selected. No fitting to these outcomes.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
proof=[dict(code='002602',ex='2026-09-24',payment='2026-09-24',gross=.08,virtual=.0797012,net=.064,source='https://static.cninfo.com.cn/finalpage/2026-09-16/1225565993.PDF'),dict(code='603678',ex='2026-10-13',payment='2026-10-13',gross=.13,virtual=.13,net=.104,source='https://static.cninfo.com.cn/finalpage/2026-09-30/1225587920.PDF'),dict(code='603012',ex='2026-09-29',payment='2026-09-29',gross=.1,virtual=.1,net=.08,source='https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12613681&stockid=603012')]
(O/'issuer_proof.json').write_text(json.dumps(proof,indent=2));action={(x['code'],x['ex']):x for x in proof}
A=np.load(P/'external_5m_local.npz');days=A['dates'].tolist();C=A['codes'].tolist();bars=A['bars'];obs=A['observed'];qual=A['quality'];price=A['price'];ref=A['reference'];active=A['active'];st=A['st'];ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(days)};grid=np.r_[575:691:5,785:901:5];E=np.cumprod(price[:,0]/ref[:,0]);plans=pd.read_csv(S/'frozen_targets.csv');assert len(plans)==18
B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].reset_index(drop=True);bd={d:j for j,d in enumerate(B.date)};breadth={d:float(B.iloc[bd[d]-1].b5) for d in plans.date};policy='base'
orders=[];daily=[];results=[];issues=[];checks=[]
p=R/'dot_native_late_5m_breadth_budget_20270102/generated.py';s=p.read_text(encoding='utf8');s=s[s.index('def fee('):s.index('for e in plans.itertuples():')]
s=s.replace("date=ev.date,","date=ev.date,group=ev.group,")
a=s.index("    if C[k]=='002241'");b=s.index("  if blocked:break",a)
s=s[:a]+"""    ex=action.get((C[k],day))
    if ex is not None:
     assert abs(price[j-1,k]-ex['virtual']-ref[j,k])<=.0051;pay=days[di[ex['payment']]+1];due[pay]=due.get(pay,0.)+qty[q]*ex['net'];corp+=1
    else:issues.append(dict(date=ev.date,group=ev.group,mode=ev.mode,capital=capital,scenario=label,policy=policy,day=day,code=C[k],prior_close=price[j-1,k],reference=ref[j,k],reason='unverified_entitlement'));blocked=True
"""+s[b:]
s=s.replace('or st[j,k] or not np.isfinite','or (side>0 and st[j,k]) or not np.isfinite')
exec(compile(s,'same_true_5m_budget_external','exec'),globals())
for e in plans.itertuples():
 for cap in [30000,50000]:
  for sc in ['normal','joint']:
   for policy in ['base','half_narrow','all_half','residual_narrow','all_residual_half']:results.append(run(e,cap,sc))
for nm,ll in [('summary',results),('orders_local',orders),('daily_local',daily),('issues',issues),('ledger_checks',checks)]:pd.DataFrame(ll).to_csv(O/(nm+'.csv'),index=False)
D=pd.DataFrame(results);K=['date','group','mode','capital','scenario'];base=D[D.policy=='base'].set_index(K);out=[]
for pol in ['half_narrow','all_half','residual_narrow','all_residual_half']:
 T=D[D.policy==pol].set_index(K);assert base.index.equals(T.index);Q=pd.DataFrame(dict(valid=base.settled&T.settled,base=base.ret,candidate=T.ret,delta=T.ret-base.ret,base_dd=base.marked_dd,candidate_dd=T.marked_dd,first= T.firstseats,base_first=base.firstseats)).reset_index();Q['policy']=pol;Q['prior_b5']=Q.date.map(breadth);out.append(Q)
Z=pd.concat(out);Z.to_csv(O/'paired.csv',index=False);summ=[]
for (cap,sc,pol),V in Z[Z.valid].groupby(['capital','scenario','policy']):
 for date,Q in list(V.groupby('date'))+[('narrow_two',V[V['mode']=='dip'])]:
  d=Q.groupby('date')[['base','candidate','delta','base_dd','candidate_dd','first','base_first']].mean();summ.append(dict(capital=cap,scenario=sc,policy=pol,date=date,groups=len(Q),dates=len(d),base=d.base.mean(),candidate=d.candidate.mean(),delta=d.delta.mean(),dd_delta=(d.candidate_dd-d.base_dd).mean(),first=d['first'].mean(),base_first=d.base_first.mean(),positive_groups=int((Q.delta>1e-9).sum()),negative_groups=int((Q.delta<-1e-9).sum())))
T=pd.DataFrame(summ);T.to_csv(O/'paired_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(paths=len(D),settled=int(D.settled.sum()),fills=len(orders),issues=len(issues),true_dates=len(plans.date.unique()),source_sha=hashlib.sha256((P/'external_5m_local.npz').read_bytes()).hexdigest()),indent=2));print(T[(T.capital==50000)&(T.scenario=='joint')].round(5).to_string(index=False),flush=True)

