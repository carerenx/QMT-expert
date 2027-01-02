from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_size_cohort_breadth_paired_evidence_20270102';O.mkdir(exist_ok=True);P=R/'dot_breadth_budget_multisource_evidence_20270102';U=R/'dot_actual_size_cohort_breadth_20270102'
protocol=dict(scope='same pre-existing clean actual1m and actual5m paired reset paths from report247; no additional samples counted from same event resolution. Transparent size cohort prior5 breadth both<=20% versus either<=20%, full budget if rule met, else actual uniform-half simulated path. Compare existing full-market half-narrow, true full and true uniform half. Missing prior cohort or uniform-half path excluded, no fabricated returns. Old original/external, late true1m broad and true5m narrow separately; 2020 only broad-only control absent uniform-half, not imputable. Date-level paired means, trim3, remove best year; no parameter tuning.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));A=pd.read_csv(P/'paired_clean.csv');B=pd.read_csv(U/'cohort_breadth.csv');Q=B[B.h==5].pivot(index='date',columns='cohort',values='breadth');F=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].reset_index(drop=True);D=F.date.tolist();di={d:j for j,d in enumerate(D)}
rows=[];missing=[]
for date in sorted(A.date.unique()):
 prior=D[di[date]-1]
 if prior not in Q.index:missing.append(dict(date=date,reason='prior_cohort_missing'));continue
 z=Q.loc[prior]
 if not np.isfinite(z).all():missing.append(dict(date=date,reason='prior_cohort_missing'));continue
 full=F.loc[di[date]-1,'b5']<=.2;both=z.large<=.2 and z.mid<=.2;either=z.large<=.2 or z.mid<=.2
 rows.append(dict(date=date,prior=prior,large=z.large,mid=z.mid,both=both,either=either,full=full))
E=pd.DataFrame(rows);E.to_csv(O/'state_map.csv',index=False);pd.DataFrame(missing,columns=['date','reason']).to_csv(O/'missing.csv',index=False);A=A.merge(E,on='date',how='inner',validate='many_to_one');A['uniform']=A.policy.isin(['uniform_half','all_half']);out=[]
K=['period','bar','date','group','capital','scenario'];C=A[A.uniform].set_index(K);B=A[A.policy=='half_narrow'].set_index(K);M=C.join(B[['candidate','dd_delta']],how='inner',rsuffix='_full');assert len(M)==len(C),len(M)
for k,z in M.iterrows():
 for pol,flag in [('both',z.both),('either',z.either),('full_market',z.full)]:
  r=z.base if flag else z.candidate;dd=0. if flag else z.dd_delta;out.append(dict(zip(K,k),policy=pol,full_budget=flag,base=z.base,uniform=z.candidate,full_market=z.candidate_full,net=r,delta=r-z.base,delta_full_market=r-z.candidate_full,dd_delta=dd,large=z.large,mid=z.mid))
T=pd.DataFrame(out);T.to_csv(O/'paired.csv',index=False);T['pool']=np.where(T.group=='original','original','external');S=[]
for (per,cap,sc,pool,pol),X in T.groupby(['period','capital','scenario','pool','policy']):
 Q=X.groupby('date')[['net','base','uniform','full_market','delta','delta_full_market','dd_delta','full_budget']].mean();z=Q.delta_full_market.to_numpy();n=len(Q);S.append(dict(period=per,capital=cap,scenario=sc,pool=pool,policy=pol,dates=n,net=Q.net.mean(),base=Q.base.mean(),uniform=Q.uniform.mean(),full_market=Q.full_market.mean(),delta_full=z.mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,dd_delta=Q.dd_delta.mean(),full_budget=Q.full_budget.mean(),changed_dates=int((abs(z)>1e-9).sum())))
S=pd.DataFrame(S);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(state_dates=len(E),paired_rows=len(T),actual_test_dates=T.date.nunique(),source_sha=hashlib.sha256((P/'paired_clean.csv').read_bytes()).hexdigest()),indent=2));print(E.to_string(index=False),flush=True);print(S.query("capital==50000 and scenario in ['strict','joint'] and policy!='full_market'").round(5).to_string(index=False),flush=True)

