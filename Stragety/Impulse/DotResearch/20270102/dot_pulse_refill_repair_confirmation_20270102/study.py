from pathlib import Path
import json,hashlib,itertools,lzma,io
import pandas as pd,numpy as np
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=D/'dot_pulse_cluster_20270102';O=R/'research/dot_pulse_refill_repair_confirmation_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Frozen existing 19 original V308 acute-dip exact 50k replay paired half/no-add, unconditional day4 add, original day3 confirmation; no new fills, no threshold optimization. Decision after third trading day (event t+2) close. Market repair fixed full market b5>20% and b5 higher than previous session before signal; sector repair at least4/6 independently verified industry ETF positive close return from event-day close to day2 close. Original ETF confirmation >0 at t+2 relative 10am entry. Rules original, always half/full, breadth AND/OR original, sector AND/OR, both AND, repair-only control. Candidate mapped to actual exact original half/fixed path, verify original mapping. Same-date actual drawdown and trim3, fixed-count within-year random placebo (diagnostic) and 60d block/family maxT, no adding new signals unlocked. External old original7 pool existing proxy base+increment on strict19 and raw nonoverlap22; same dates correlated, not new actual fills. Separate 23 original continuous dip events actual daily NAV decomposition prior three days vs later, not independent of budget decision, compare ETF later return only descriptive. No broker, no promotion from in-sample state gate.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});N=N[N.code=='510300'].set_index('date').sort_index();cal=N.index.tolist();di={d:i for i,d in enumerate(cal)};B=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal)
S=pd.read_csv(R/'research/dot_sector_etf_actual_daily_source_20270102/adjusted_daily.csv',dtype={'code':str});Q=S.pivot(index='date',columns='code',values='signal_index').reindex(cal);dates0=set(pd.read_csv(P/'proxy_paths.csv').date);V=pd.read_csv(P/'strict_existing.csv');dates0|=set(V.date)
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual' and mode=='dip'");dates0|=set(E.start)
states=[]
for d in sorted(dates0):
 j=di[d];assert j+2<len(N);p=float(B.b5.iloc[j-1]);f=float(B.b5.iloc[j+2]);r=Q.iloc[j+2]/Q.iloc[j]-1;sector_ok=r.notna().all();pos=int((r>0).sum()) if sector_ok else -1
 states.append(dict(date=d,decision=cal[j+2],prior_b5=p,repair_b5=f,breadth_repair=bool(f>.2 and f>p),sector_positive=pos,sector_repair=bool(pos>=4),sector_valid=bool(sector_ok)))
G=pd.DataFrame(states);G.to_csv(O/'repair_features.csv',index=False)
def rule(z):
 c=bool(z.confirmed);b=bool(z.breadth_repair);s=bool(z.sector_repair)
 return {'original':c,'half':False,'fixed':True,'breadth_and':c and b,'breadth_or':c or b,'sector_and':c and s,'sector_or':c or s,'both_and':c and b and s,'repair_only':b and s}
V=V.merge(G,on='date',validate='one_to_one');assert len(V)==19 and np.max(abs(V.original-np.where(V.confirmed,V.fixed,V.half)))<1e-8;assert np.max(abs(V.dd_original-np.where(V.confirmed,V.dd_fixed,V.dd_half)))<1e-8
rows=[]
for z in V.itertuples():
 for name,flag in rule(z).items():
  ret=z.fixed if flag else z.half;dd=z.dd_fixed if flag else z.dd_half
  rows.append(dict(date=z.date,decision=z.decision,policy=name,add=flag,original_add=bool(z.confirmed),breadth_repair=z.breadth_repair,sector_repair=z.sector_repair,ret=ret/100,original=z.original/100,delta=(ret-z.original)/100,dd=dd/100,dd_delta=(dd-z.dd_original)/100,half=z.half/100,fixed=z.fixed/100))
J=pd.DataFrame(rows);J.to_csv(O/'strict_pairs.csv',index=False);out=[];ci=[]
for arm,T in J.groupby('policy'):
 for per,W in [('all',T),('early',T[T.date<'2024-01-01']),('recent',T[T.date>='2024-01-01'])]:
  q=W.delta.to_numpy();ret=W.ret.to_numpy();out.append(dict(policy=arm,period=per,dates=len(W),adds=W['add'].sum(),mean=ret.mean(),original=W.original.mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,worst_dd=W.dd.min(),avg_dd=W.dd.mean(),orig_worst_dd=(W.dd-W.dd_delta).min(),dd_change=W.dd_delta.mean()))
  if len(W)>=8:
   g=pd.DataFrame({'g':W.date.map(di)//60,'d':q}).groupby('g').d.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);x=g[rng.integers(0,len(g),(10000,len(g)))].sum(1);v=x[:,0]/x[:,1];ci.append(dict(policy=arm,period=per,dates=len(W),delta=q.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
U=pd.DataFrame(out);U.to_csv(O/'strict_summary.csv',index=False);pd.DataFrame(ci).to_csv(O/'block_ci.csv',index=False)
# Family confidence across all four gates using correlated dates and exact same original path.
arms=['breadth_and','breadth_or','sector_and','sector_or','both_and','repair_only'];X=J[J.policy.isin(arms)].pivot(index='date',columns='policy',values='delta').reindex(columns=arms);x=X.to_numpy();g=np.array([di[d]//60 for d in X.index]);nb=len(set(g));mu=x.mean(0);u=np.array([(x[g==b]-mu).sum(0) for b in np.unique(g)]);se=np.sqrt(nb/(nb-1)*(u*u).sum(0))/len(x);sign=np.array(list(itertools.product([-1.,1.],repeat=nb)));z=sign@u/len(x);z=np.divide(z,se,out=np.zeros_like(z),where=se>1e-12);crit=np.quantile(abs(z).max(1),.95);pd.DataFrame({'policy':arms,'mean':mu,'sim_lo':mu-crit*se,'sim_hi':mu+crit*se}).to_csv(O/'family_ci.csv',index=False)
# Same count placebo across original strict dates by period, preserve known confirmation frequency and fixed-add effects.
rng=np.random.default_rng(20270102);place=[]
for arm,T in J.groupby('policy'):
 T=T.sort_values('date');actual=T.ret.mean();v=np.tile(T.half.to_numpy(),(10000,1));inc=(T.fixed-T.half).to_numpy()
 for y in sorted(set(T.date.str[:4])):
  ix=np.flatnonzero(T.date.str.startswith(y));k=int(T['add'].iloc[ix].sum())
  if k:
   rr=rng.random((len(v),len(ix))).argsort(axis=1)[:,:k];np.put_along_axis(v,ix[rr],np.take(T.fixed.to_numpy(),ix[rr]),axis=1)
 place.append(dict(policy=arm,adds=int(T['add'].sum()),actual=actual,random_mean=v.mean(),percentile=(v.mean(1)<=actual).mean()))
pd.DataFrame(place).to_csv(O/'fixed_count_placebo.csv',index=False)
P0=pd.read_csv(P/'proxy_paths.csv').merge(G,on='date');pr=[]
for z in P0.itertuples():
 for name,flag in rule(z).items():pr.append(dict(group=z.group,scope=z.scope,date=z.date,policy=name,add=flag,ret=z.base+(z.increment if flag else 0.),original=z.base+(z.increment if z.confirmed else 0.)))
K=pd.DataFrame(pr);K.to_csv(O/'proxy_pairs.csv',index=False);pr=[]
for key,W in K.groupby(['scope','policy']):
 for per,T in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01'])]:
  a=T.groupby('date').agg(ret=('ret','mean'),original=('original','mean'));q=(a.ret-a.original).to_numpy()
  if len(a):pr.append(dict(scope=key[0],policy=key[1],period=per,dates=len(a),groups=T.group.nunique(),net=a.ret.mean(),original=a.original.mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan))
pd.DataFrame(pr).to_csv(O/'proxy_summary.csv',index=False)
# Exact continuous actual daily post-confirmation return attribution, not counterfactual add.
p=D/'dot_native_dividend_tax_audit_20270102/daily_aggregate.csv.manifest.json';m=json.loads(p.read_text());raw=lzma.decompress(b''.join((p.parent/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(raw).hexdigest()==m['sha256'];C=pd.read_csv(io.BytesIO(raw)).pivot(index='date',columns='capital',values='original_nav').sort_index();HF=pd.read_csv(R/'research/dot_dynamic_constituent_independent_hf_20270102/etf_clock_daily.csv').set_index('date');rr=[]
for a in E.itertuples():
 if a.start not in HF.index:continue
 j=di[a.start];t=min(j+12,di[a.last]);entry=N.market_adj.iloc[j]*HF.loc[a.start].at10/N.raw_close.iloc[j];recovery=N.market_adj.iloc[j+2]/entry-1;before=cal[j-1];d0=cal[j+2];last=cal[t];feat=G[G.date==a.start].iloc[0]
 for cap in [20000,30000,50000]:
  start=float(cap) if before not in C.index else C.loc[before,cap];mid=C.loc[d0,cap];end=C.loc[last,cap];rr.append(dict(date=a.start,capital=cap,confirmed=recovery>0,recovery=recovery,breadth_repair=feat.breadth_repair,sector_repair=feat.sector_repair,first3=mid/start-1,after_decision=end/mid-1,etf_after=N.market_adj.loc[last]/N.market_adj.loc[d0]-1))
pd.DataFrame(rr).to_csv(O/'continuous_forward_attribution.csv',index=False);(O/'result.json').write_text(json.dumps(dict(strict_dates=V.date.nunique(),proxy_dates=K.date.nunique(),strict_pairs=len(J),continuous_dates=len(set(x['date'] for x in rr)),positive_family_ci=int((mu-crit*se>0).sum())),indent=2));print(U.query("period=='all'").round(5).to_string(index=False));print(pd.DataFrame(pr).query("scope=='strict_dates' and period=='all'").round(5).to_string(index=False),flush=True)

