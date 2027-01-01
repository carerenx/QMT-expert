from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_margin_prequential_guard_20270102';O.mkdir(exist_ok=True)
folders=['dot_jump_threshold_2020_verified_entitlement_20270102','dot_jump_threshold_verified_margin_20270102']
protocol=dict(purpose='retrospective prequential evidence check for 2.6 candidate, after selection; only eligible edge reset outcomes matured before next event. Not new independent backtest. All true minute simulated returns, original and external non-overlap, two capital and pressure cases; no venue trading. Prior policy: accept trade by default; only skip next borderline event if at least 5 distinct earlier edge dates all four original and external mean returns negative and >=60% earlier dates negative; stricter 8-date minimum sensitivity. Note historical date selection and account clock feedback not included; cannot promote on this alone.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
DD=[]
for folder in folders:
 q=pd.read_csv(R/folder/'rounds.csv');a=pd.read_csv(R/folder/'date_aggregate.csv')
 assert len(q)==len(a)
 keys=['group','capital','pressure','start'];assert q[keys].equals(a[keys]);q['valid']=a.valid;q['edge']=a['margin']=='2.5to2.6';DD.append(q)
D=pd.concat(DD,ignore_index=True);E=D[D.valid&D.edge].copy();periods=sorted(E.start.unique());assert len(periods)==10
# At each edge date aggregate original and external across same date, avoiding security-pool pseudo-independence.
W=[]
for (dt,cap,press),Q in E.groupby(['start','capital','pressure']):
    for scope,T in [('original',Q[Q.group=='original']),('external',Q[Q.group!='original'])]:
        if T.empty:continue
        W.append(dict(date=dt,capital=cap,pressure=press,scope=scope,ret=T.ret.mean(),groups=len(T),mature=T.end.max()))
A=pd.DataFrame(W);A.to_csv(O/'edge_date_outcomes.csv',index=False);keys=sorted(set(zip(A.capital,A.pressure,A.scope)));assert len(keys)==8
rules=[]
for min_n in [5,8]:
 for date in periods:
    prior=A[(A.date<date)&(A.mature<date)];co=[]
    for (cap,press,scope),V in prior.groupby(['capital','pressure','scope']):
        n=V.date.nunique();co.append(dict(capital=cap,pressure=press,scope=scope,dates=n,mean=V.ret.mean(),negative=(V.ret<0).mean()))
    skip=len(co)==len(keys) and all(x['dates']>=min_n and x['mean']<0 and x['negative']>=.6 for x in co)
    for k in keys:
        now=A[(A.date==date)&(A.capital==k[0])&(A.pressure==k[1])&(A.scope==k[2])]
        if now.empty:continue
        v=now.iloc[0];z=next((x for x in co if (x['capital'],x['pressure'],x['scope'])==k),dict(dates=0,mean=np.nan,negative=np.nan))
        rules.append(dict(min_prior=min_n,date=date,capital=k[0],pressure=k[1],scope=k[2],prior_dates=z['dates'],prior_mean=z['mean'],prior_negative=z['negative'],skip=skip,trade_return=v.ret,policy_return=0. if skip else v.ret,delta=-v.ret if skip else 0.))
S=pd.DataFrame(rules);S.to_csv(O/'prequential.csv',index=False);out=S.groupby(['min_prior','capital','pressure','scope']).agg(dates=('date','size'),skip=('skip','sum'),trade=('trade_return','sum'),policy=('policy_return','sum'),delta=('delta','sum')).reset_index()
# Show explicit pre-2024 prior evidence, and 2024+ independent time only in chronology, already used in discovery.
Q=A[A.date<'2024-01-01'].groupby(['capital','pressure','scope']).agg(dates=('date','size'),mean=('ret','mean'),neg=('ret',lambda x:(x<0).mean())).reset_index();Q.to_csv(O/'prior_2024.csv',index=False);out.to_csv(O/'summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(edge_dates=len(periods),all_valid_paths=len(E),decision_dates=int(S[S.min_prior==5].drop_duplicates('date').skip.sum()),decision_dates_strict=int(S[S.min_prior==8].drop_duplicates('date').skip.sum())),indent=2))
print('pre2024',Q.round(5).to_string(index=False),flush=True);print(S[(S.capital==50000)&(S.pressure=='strict')&(S.scope=='original')].round(5).to_string(index=False),flush=True);print(out.round(5).to_string(index=False),flush=True)

