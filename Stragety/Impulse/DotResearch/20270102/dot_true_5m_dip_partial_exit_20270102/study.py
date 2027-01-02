from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_true_5m_dip_partial_exit_20270102';O.mkdir(exist_ok=True)
protocol=dict(scope='old 19 actual 1m aggregated 5m dip events + new late 3 original and 2 external narrow true5m dates (six external pools); same previously verified target selection, 3/5w normal/joint, identical corporate action and min fees, original first/refill/12-day exit except partial policy. Use prior completed daily marked NAV ONLY after original refill day, trade next day via actual pessimistic 5m fills, lot half of each available position, never less than one lot retained except final exit. No exit on same day as entry/refill, no repeated discretionary sales. Pending partial shares retry actual subsequent sessions until original full exit. Residual unfilled BUY budgets cancelled on trigger; no re-entry. Initial draft audit identified 23 post-trigger buys in remaining budgets, corrected before final runs. No parameters tuned.',rules='base, target4: once last prior close total account return >=4% after rel>=4; trailing4_2: once previously observed close peak return >=4% and prior close gives back >=2 percentage points; calendar5: once rel=5. Sell floor(available_shares/200)*100 per stock. All retain fixed 12-day full exit. Compare partial policies vs fixed original and DD; 5m alternate not original 1m claim. Date-level external means and no duplication of late 11/19.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
def patch(s):
 a=s.index('def factor(ev):');b=s.index('def allocated(',a);s=s[:a]+'def factor(ev):return 1.\n'+s[b:]
 old='nfill=0\n for j in range';assert s.count(old)==1
 s=s.replace(old,'nfill=0;pending=np.zeros(5,np.int64);trigger="";lastnav=float(capital);peaknav=float(capital);partial_fills=0;partial_shares=0\n for j in range')
 old='  if rel==3 and confirm:';assert s.count(old)==1
 s=s.replace(old,'''  if rel>=4 and rel<hold and not trigger and policy!='base':
   signal=(policy=='target4' and lastnav>=capital*1.04) or (policy=='trailing4_2' and peaknav>=capital*1.04 and peaknav-lastnav>=capital*.02) or (policy=='calendar5' and rel==5)
   if signal:
    trigger=day;pending=(opening_available//200)*100;bud[:]=0.
  if rel==3 and confirm:''')
 old='  side=1 if rel<hold else -1';assert s.count(old)==1
 s=s.replace(old,'  partial_day=bool(rel<hold and trigger and pending.any());side=-1 if rel>=hold or partial_day else 1')
 old='     if n<=0:continue';assert s.count(old)==1
 s=s.replace(old,'     if partial_day:n=min(n,int(pending[q]),int(opening_available[q]//100)*100)\n     if n<=0:continue')
 old='     qty[q]+=side*n;cash-=side*g+f';assert s.count(old)==1
 s=s.replace(old,'     if partial_day:pending[q]-=n;partial_fills+=1;partial_shares+=n\n     qty[q]+=side*n;cash-=side*g+f')
 old='curve.append(nav);min_cash=min(min_cash,cash);dn+=1';assert s.count(old)==1
 s=s.replace(old,old+';lastnav=nav;peaknav=max(peaknav,nav)')
 old='return dict(date=ev.date,';assert s.count(old)==1
 s=s.replace(old,'return dict(trigger=trigger,partial_fills=partial_fills,partial_shares=partial_shares,date=ev.date,')
 return s
rules="['base','target4','trailing4_2','calendar5']";orig="['base','half_narrow','all_half','residual_narrow','all_residual_half']"
# Old aggregated true 1m; all corporate adjustments remain from the verified old executor.
oldpath=R/'dot_native_old_5m_breadth_budget_20270102/generated.py';s=oldpath.read_text(encoding='utf8').replace("O=R/'dot_native_old_5m_breadth_budget_20270102'","O=R/'dot_true_5m_dip_partial_exit_20270102/old'")
s=s.replace("exec(compile(s,'same_conservative_5m_executor','exec'),globals())","s=patch(s);exec(compile(s,'same_conservative_5m_executor','exec'),globals())");s=s.replace(orig,rules);s=s[:s.index('D0=pd.DataFrame(results)')]
(O/'old_generated.py').write_text(s,encoding='utf8');exec(compile(s,'old_partial_exit','exec'),globals())
# Important: generated script overwrites O, reset root after execution.
O=R/'dot_true_5m_dip_partial_exit_20270102';latepath=R/'dot_native_late_5m_breadth_budget_20270102/generated.py';s=latepath.read_text(encoding='utf8').replace("O=R/'dot_native_late_5m_breadth_budget_20270102'","O=R/'dot_true_5m_dip_partial_exit_20270102/late'").replace("plans=pd.read_csv(P/'rank_summary.csv')","plans=pd.read_csv(P/'rank_summary.csv');plans=plans[plans['mode']=='dip'].copy()").replace(orig,rules)
s=patch(s);(O/'late_generated.py').write_text(s,encoding='utf8');exec(compile(s,'late_partial_exit','exec'),globals())
O=R/'dot_true_5m_dip_partial_exit_20270102';extpath=R/'dot_late_5m_external_breadth_budget_20270102/study.py';s=extpath.read_text(encoding='utf8').replace("O=R/'dot_late_5m_external_breadth_budget_20270102'","O=R/'dot_true_5m_dip_partial_exit_20270102/external'").replace("assert len(plans)==18","assert len(plans)==18;plans=plans[plans['mode']=='dip'].copy()").replace(orig,rules)
s=s.replace("exec(compile(s,'same_true_5m_budget_external','exec'),globals())","s=patch(s);exec(compile(s,'same_true_5m_budget_external','exec'),globals())");s=s[:s.index('D=pd.DataFrame(results)')]
(O/'external_generated.py').write_text(s,encoding='utf8');exec(compile(s,'external_partial_exit','exec'),globals());O=R/'dot_true_5m_dip_partial_exit_20270102'
p0=[];checks=[]
for label,srcp in [('old','dot_native_old_5m_breadth_budget_20270102'),('late','dot_native_late_5m_breadth_budget_20270102'),('external','dot_late_5m_external_breadth_budget_20270102')]:
 D=pd.read_csv(O/label/'summary.csv');B0=pd.read_csv(R/srcp/'summary.csv');B0=B0[(B0.policy=='base')&(B0['mode']=='dip')]
 if 'group' not in D:D['group']='original';B0['group']='original'
 K=['date','group','mode','capital','scenario'];B=D[D.policy=='base'].set_index(K);B0=B0.set_index(K);assert B.index.equals(B0.index) and max(abs(B.ret-B0.ret))<1e-10
 for pol in ['target4','trailing4_2','calendar5']:
  T=D[D.policy==pol].set_index(K);assert T.index.equals(B.index)
  Q=pd.DataFrame(dict(valid=B.settled&T.settled,base=B.ret,candidate=T.ret,delta=T.ret-B.ret,base_dd=B.marked_dd,candidate_dd=T.marked_dd,trigger=T.trigger,partial_fills=T.partial_fills,partial_shares=T.partial_shares)).reset_index();Q['policy']=pol;Q['period']=label;p0.append(Q)
 c=pd.read_csv(O/label/'ledger_checks.csv');c['period']=label;checks.append(c);orders0=pd.read_csv(O/label/'orders_local.csv');k0=['date','capital','scenario','policy']+(['group'] if 'group' in orders0 else []);v=orders0.merge(D[k0+['trigger']],on=k0,validate='many_to_one');assert not ((v.trigger.notna())&(v.day>=v.trigger)&(v.side>0)).any()
T=pd.concat(p0);T.to_csv(O/'paired.csv',index=False);pd.concat(checks).to_csv(O/'ledger_checks.csv',index=False);B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].reset_index(drop=True);di={d:j for j,d in enumerate(B.date)};T['broad']=T.date.map(lambda x:B.iloc[di[x]-1].b5<=.2);out=[]
for (per,cap,sc,po),W in T[T.valid].groupby(['period','capital','scenario','policy']):
 for scope,Q in [('all',W),('broad',W[W.broad]),('narrow',W[~W.broad])]:
  if Q.empty:continue
  D=Q.groupby('date')[['base','candidate','delta','base_dd','candidate_dd','partial_fills','partial_shares']].mean();z=D.delta.to_numpy()
  out.append(dict(period=per,capital=cap,scenario=sc,policy=po,scope=scope,dates=len(D),paths=len(Q),base=D.base.mean(),candidate=D.candidate.mean(),delta=z.mean(),dd_delta=(D.candidate_dd-D.base_dd).mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,trigger_paths=int(Q.trigger.notna().sum()),actual_partial_paths=int((Q.partial_fills>0).sum()),partial_shares=int(Q.partial_shares.sum()),wins=int((z>1e-9).sum()),losses=int((z<-1e-9).sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paired=len(T),paths=int(len(T)*4/3),valid=int(T.valid.sum()),partial_paths=int((T.partial_fills>0).sum()),source_sha={x.parent.name+'/'+x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in [oldpath,latepath,extpath]}),indent=2));print(S.query("capital==50000 and scenario=='joint' and scope=='all'").round(5).to_string(index=False),flush=True)



