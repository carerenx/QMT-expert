from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_narrow_budget_minimum_seat_gate_20270102';O.mkdir(exist_ok=True);P=R/'dot_breadth_budget_multisource_evidence_20270102';L=R/'dot_pulse_capital_minimum_viability_20270102';E=R/'dot_late_5m_external_narrow_source_20270102';A0=R/'dot_late_5m_external_narrow_audit_20270102'
protocol=dict(scope='minimum diversity seat gate, not selected by outcomes. Known 10am conservative limit + one-lot fees, native same targets. Broad full; narrow if half allocation is estimated to afford >=3 of five original seats use existing half; if half<3 and base>=3 choose residual-preserving existing 5m arm; base if base<3. For exact1m original reset no residual arm available, fallback base. No forecast on realized fills; known pre-order quotes only. Old original 19 true1m and same historical aggregate5m separate calibration; late original three and late external two true5m. 2020 lacks uniform actual comparison, old external 1m no prequote data in this task excluded. Compare full-market half existing, base and predicted affordability, actual date-level returns/DD/first seats; no promotion unless robust.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));A=pd.read_csv(P/'paired_clean.csv');A=A[A.period!='2020_extension'].copy();N=pd.read_csv(L/'lot_cost_local.csv',dtype={'code':str});N=N[N['mode']=='dip'];cost={}
for d,Q in N.groupby('date'):
 v=Q.one_lot_cost.to_numpy();assert len(v)==5;cost[d,'original']=v
Q=pd.read_csv(E/'observed_rank_local.csv',dtype={'code':str});Q=Q[(Q['mode']=='dip')&Q.valid];Z=np.load(A0/'external_5m_local.npz');D=Z['dates'].tolist();C=Z['codes'].tolist();di={d:j for j,d in enumerate(D)};ci={c:k for k,c in enumerate(C)};ref=Z['reference']
for (d,g),W in Q.groupby(['date','group']):
 assert len(W)==5;v=[]
 for x in W.itertuples():
  r=ref[di[d],ci[x.code]];p=math.floor(min(x.actual5m_price*1.01,r*1.095)*100+1e-8)/100;gross=p*100;v.append(gross+max(5.,gross*.0003)+gross*.00252)
 cost[d,g]=np.array(v)
K=['period','bar','date','group','capital','scenario'];B=A[A.policy=='half_narrow'].set_index(K);R0=A[A.policy=='residual_narrow'].set_index(K);rows=[];skipped=[]
for k,x in B.iterrows():
 per,bar,d,g,cap,sc=k
 if (d,g) not in cost or (bar=='1m' and g!='original'):skipped.append(dict(period=per,bar=bar,date=d,group=g,capital=cap,scenario=sc,reason='missing_same_target_prequote_cost'));continue
 v=cost[d,g];base=int((v<=cap*.5/5).sum());half=int((v<=cap*.25/5).sum());assert base>=half
 if x.broad:pol='base'
 elif half>=3:pol='half'
 elif base>=3 and k in R0.index:pol='residual'
 else:pol='base'
 if pol=='half':ret=x.candidate;dd=x.dd_delta;first=x['first']
 elif pol=='residual':z=R0.loc[k];ret=z.candidate;dd=z.dd_delta;first=z['first']
 else:ret=x.base;dd=0.;first=x.base_first
 rows.append(dict(period=per,bar=bar,date=d,group=g,capital=cap,scenario=sc,broad=x.broad,base_seats_est=base,half_seats_est=half,selected=pol,base=x.base,existing_half=x.candidate,candidate=ret,delta_half=ret-x.candidate,delta_base=ret-x.base,dd_delta=dd,base_first=x.base_first,half_first=x['first'],candidate_first=first))
T=pd.DataFrame(rows);T.to_csv(O/'paired.csv',index=False);pd.DataFrame(skipped).to_csv(O/'skipped.csv',index=False);T['pool']=np.where(T.group=='original','original','external');out=[]
for (per,cap,sc,pool),W in T.groupby(['period','capital','scenario','pool']):
 for scope,Q in [('all',W),('narrow',W[~W.broad]),('broad',W[W.broad])]:
  if Q.empty:continue
  Z=Q.groupby('date')[['base','existing_half','candidate','delta_half','delta_base','dd_delta','base_first','half_first','candidate_first']].mean();z=Z.delta_half.to_numpy();n=len(Z);out.append(dict(period=per,capital=cap,scenario=sc,pool=pool,scope=scope,dates=n,paths=len(Q),base=Z.base.mean(),existing_half=Z.existing_half.mean(),candidate=Z.candidate.mean(),delta_half=z.mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,dd_delta=Z.dd_delta.mean(),base_first=Z.base_first.mean(),half_first=Z.half_first.mean(),candidate_first=Z.candidate_first.mean(),selected_base=int((Q.selected=='base').sum()),selected_half=int((Q.selected=='half').sum()),selected_residual=int((Q.selected=='residual').sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paired_rows=len(T),dates=T.date.nunique(),skipped=len(skipped),source_sha=hashlib.sha256((P/'paired_clean.csv').read_bytes()).hexdigest()),indent=2));print(S.query("capital==50000 and scenario in ['strict','joint'] and scope in ['all','narrow']").round(5).to_string(index=False),flush=True)

