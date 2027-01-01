from pathlib import Path
import pandas as pd,numpy as np,json
O=Path(__file__).parent;R=O.parent;d=pd.read_csv(O/'rounds.csv');bad=pd.read_csv(O/'invalid_quotes.csv');d['valid']=d.settled&~d.runid.isin(set(bad.runid));keys=['group','capital','start','pressure'];a=d[d.variant=='base'].set_index(keys)
rows=[];out=[]
for variant in ['intraday','overnight']:
 b=d[d.variant==variant].set_index(keys);assert a.index.equals(b.index)
 x=pd.DataFrame({'valid':a.valid&b.valid,'base':a.ret_mark,'candidate':b.ret_mark,'delta':b.ret_mark-a.ret_mark,'base_dd':a.dd,'candidate_dd':b.dd,'dd_delta':b.dd-a.dd,'intra_delta':b.mean_intra_vol-a.mean_intra_vol,'overnight_delta':b.mean_overnight_vol-a.mean_overnight_vol,'total_vol_delta':b.mean_daily_vol-a.mean_daily_vol,'changed':b.changed,'invested_delta':b.invested-a.invested,'fee_delta':b.fees-a.fees}).reset_index()
 x['variant']=variant;assert (abs(x.loc[x.changed==0,'delta'])<1e-10).all();rows.append(x);V=x[x.valid].copy()
 for (cap,p),Z in V.groupby(['capital','pressure']):
  for scope,Q in [('original',Z[Z.group=='original']),('external',Z[Z.group!='original']),('all',Z)]:
   for period,W in [('all',Q),('early',Q[Q.start<'2024-01-01']),('recent',Q[Q.start>='2024-01-01'])]:
    if W.empty:continue
    v=W.groupby('start')[['delta','base','candidate','dd_delta','intra_delta','overnight_delta','invested_delta']].mean();n=len(v);rng=np.random.default_rng(20270102);ix=rng.integers(0,n,(10000,n));boot=v.delta.to_numpy()[ix].mean(1)
    out.append(dict(capital=cap,pressure=p,scope=scope,period=period,variant=variant,pairs=len(W),dates=n,changed_pairs=int((W.changed>0).sum()),mean_replaced=W.changed.mean(),base=v.base.mean(),candidate=v.candidate.mean(),delta=v.delta.mean(),trim3=np.sort(v.delta)[:-3].mean() if n>3 else np.nan,ci_lo=np.quantile(boot,.025),ci_hi=np.quantile(boot,.975),dd_delta=v.dd_delta.mean(),intra_delta=v.intra_delta.mean(),overnight_delta=v.overnight_delta.mean(),invested_delta=v.invested_delta.mean(),wins=int((v.delta>0).sum()),losses=int((v.delta<0).sum())))
X=pd.concat(rows);S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);X.to_csv(O/'paired_aggregate.csv',index=False);(O/'diagnostic_result.json').write_text(json.dumps(dict(pairs=len(X),valid=int(X.valid.sum()),invalid=int((~X.valid).sum()),source='actual old minute historical seven pools, pair by unique date, normal/half liquidity only, no joint pressure claim'),indent=2));print(S[(S.period=='all')&(S.scope!='all')].round(5).to_string(index=False),flush=True)

