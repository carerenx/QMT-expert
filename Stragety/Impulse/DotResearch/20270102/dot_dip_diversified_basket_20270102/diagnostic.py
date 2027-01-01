from pathlib import Path
import pandas as pd,numpy as np,json
O=Path(__file__).parent;R=O.parent;d=pd.read_csv(O/'rounds.csv');bad=pd.read_csv(O/'invalid_quotes.csv');d['valid']=d.settled&~d.runid.isin(set(bad.runid));keys=['group','capital','start','pressure'];a=d[d.variant=='base'].set_index(keys);b=d[d.variant=='diverse'].set_index(keys);assert a.index.equals(b.index)
old=pd.read_csv(R/'dot_actual_breadth_minute_budget_20270102/rounds.csv');old=old[old.variant=='base'].set_index(keys);assert set(a.index)==set(old.index);old=old.reindex(a.index);assert abs(a.ret_mark-old.ret_mark).max()<1e-10
x=pd.DataFrame({'valid':a.valid&b.valid,'base':a.ret_mark,'diverse':b.ret_mark,'delta':b.ret_mark-a.ret_mark,'base_dd':a.dd,'diverse_dd':b.dd,'dd_delta':b.dd-a.dd,'base_corr':a.mean_corr,'diverse_corr':b.mean_corr,'base_maxcorr':a.max_corr,'diverse_maxcorr':b.max_corr,'corr_delta':b.mean_corr-a.mean_corr,'vol_delta':b.mean_vol-a.mean_vol,'changed':b.changed,'invested_delta':b.invested-a.invested,'fee_delta':b.fees-a.fees}).reset_index()
assert (abs(x.loc[x.changed==0,'delta'])<1e-10).all();V=x[x.valid].copy();out=[]
def stats(z):
 v=z.groupby('start')[['delta','base','diverse','dd_delta','corr_delta','vol_delta','invested_delta']].mean();n=len(v);rng=np.random.default_rng(20270102);ix=rng.integers(0,n,(10000,n));boot=v.delta.to_numpy()[ix].mean(1)
 return dict(pairs=len(z),dates=n,changed_pairs=int((z.changed>0).sum()),mean_replaced=z.changed.mean(),base=v.base.mean(),diverse=v.diverse.mean(),delta=v.delta.mean(),trim3=np.sort(v.delta)[:-3].mean() if n>3 else np.nan,ci_lo=np.quantile(boot,.025),ci_hi=np.quantile(boot,.975),dd_delta=v.dd_delta.mean(),corr_delta=v.corr_delta.mean(),vol_delta=v.vol_delta.mean(),invested_delta=v.invested_delta.mean(),wins=int((v.delta>0).sum()),losses=int((v.delta<0).sum()))
for (cap,p),Z in V.groupby(['capital','pressure']):
 for scope,Q in [('original',Z[Z.group=='original']),('external',Z[Z.group!='original']),('all',Z)]:
  for period,W in [('all',Q),('early',Q[Q.start<'2024-01-01']),('recent',Q[Q.start>='2024-01-01'])]:
   if len(W):out.append(dict(capital=cap,pressure=p,scope=scope,period=period,**stats(W)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);x.to_csv(O/'paired_aggregate.csv',index=False);(O/'diagnostic_result.json').write_text(json.dumps(dict(pairs=len(x),valid=len(V),invalid=len(x)-len(V),unchanged_exact=int((x.changed==0).sum()),baseline_max_diff=float(abs(a.ret_mark-old.ret_mark).max()),source='actual historical seven pools, 19 dates; paired normal and half liquidity; no joint claim'),indent=2));print(S[S.period=='all'].round(5).to_string(index=False));print(S[(S.scope=='external')&(S.period!='all')].round(5).to_string(index=False),flush=True)

