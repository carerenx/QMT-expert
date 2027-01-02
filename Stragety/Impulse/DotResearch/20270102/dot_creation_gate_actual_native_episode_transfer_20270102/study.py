from pathlib import Path
import json,hashlib,lzma
import numpy as np,pandas as pd
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=R/'research/dot_cross_index_etf_creation_confirmation_20270102';O=R/'research/dot_creation_gate_actual_native_episode_transfer_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Same frozen M300 issuer creation/redemption rules (>=two index positive/negative fifth-session share flows, 0.5% band, share lag2 primary), transferred to actual original continuous native minute-ledger event partitions before seeing this result. 60 original actual pulse start dates and subsequent cash settlement, 2/3/5w exact native daily endpoint mark; 3/5w episode return matches archived actual allminute 197. Original pre-reference/stock-bonus correction ledger from188. Gate arithmetic on realized same-date return, not re-execution, no claims about new signals unlocked/lot refill. Compare three panels at overlapping dates and all support; 5m reset outcome paired with original minute continuous return only on identical dates, different capital accumulation and timing. Early/recent and calendar blocks, no candidate training. Same source and dates correlated, not independent statistical replication. Only_creation, half_no_creation, half_redemption exactly from M300.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
p=D/'dot_native_dividend_tax_audit_20270102/daily_aggregate.csv.manifest.json';m=json.loads(p.read_text());raw=lzma.decompress(b''.join((p.parent/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(raw).hexdigest()==m['sha256'];from io import BytesIO
N=pd.read_csv(BytesIO(raw)).pivot(index='date',columns='capital',values='original_nav').sort_index();dates=N.index.tolist();di={d:i for i,d in enumerate(dates)}
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("policy=='har_residual'");Z=E[E.capital==30000].sort_values('start');F=pd.read_csv(D/'dot_native_actual_minute_risk_20270102/summary.csv')
rows=[]
for cap in (20000,30000,50000):
 v=np.r_[cap,N[cap].to_numpy()];T=E[E.capital==cap].set_index('start')
 for a in Z.itertuples():
  i,j=di[a.start],di[a.last];ret=v[j+1]/v[i]-1;dd=np.nan
  if cap!=20000:
   assert abs(ret-T.loc[a.start].base)<1e-10;dd=T.loc[a.start].base_minute_dd
  rows.append(dict(capital=cap,date=a.start,last=a.last,mode=a.mode,days=j-i+1,capital_start=v[i],capital_end=v[j+1],ret=ret,actual_minute_episode_dd=dd))
B=pd.DataFrame(rows);B.to_csv(O/'native_episode_reproduction.csv',index=False);assert len(B)==180
A=pd.read_csv(P/'daily_states.csv');J=B.merge(A,on='date',how='inner');J['creation']=J.pos5>=2;J['redemption']=J.neg5>=2
J['only_creation']=J.ret.where(J.creation,0);J['half_no_creation']=J.ret.where(J.creation,J.ret*.5);J['half_redemption']=J.ret.where(~J.redemption,J.ret*.5)
J.to_csv(O/'paired_native_episodes.csv',index=False);S=J[J.panel=='primary_mix'][['date','mode','capital','lag']].drop_duplicates();W=J.merge(S,on=['date','mode','capital','lag'],how='inner')
out=[];boot=[]
for support,T in [('all_support',J),('common_support',W)]:
 for key,V in T.groupby(['panel','lag','capital','mode']):
  for period,Y in [('all',V),('early',V[V.date<'2024-01-01']),('recent',V[V.date>='2024-01-01'])]:
   if Y.empty:continue
   for arm in ['only_creation','half_no_creation','half_redemption']:
    delta=Y[arm]-Y.ret;out.append(dict(support=support,panel=key[0],lag=key[1],capital=key[2],mode=key[3],period=period,policy=arm,dates=len(Y),base=Y.ret.mean(),candidate=Y[arm].mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,creation=Y.creation.sum(),redemption=Y.redemption.sum(),base_total_dollars=(Y.capital_start*Y.ret).sum(),fixed_start_delta_dollars=(Y.capital_start*delta).sum(),diagnostic_log_diff=np.log1p(Y[arm]).sum()-np.log1p(Y.ret).sum()))
    if len(Y)>7:
     G=pd.DataFrame({'b':Y.date.map(di)//60,'v':delta}).groupby('b').v.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);x=G[rng.integers(0,len(G),(10000,len(G)))].sum(1);v=x[:,0]/x[:,1];boot.append(dict(support=support,panel=key[0],lag=key[1],capital=key[2],mode=key[3],period=period,policy=arm,dates=len(Y),blocks=len(G),delta=delta.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
U=pd.DataFrame(out);U.to_csv(O/'native_summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'native_block_ci.csv',index=False)
# Cross-granularity actual same event, use common source and same cap and lag.
P5=pd.read_csv(P/'pulse_paired.csv');P5=P5[P5.scenario=='joint'];K=J.merge(P5,on=['date','panel','lag','mode','capital'],suffixes=('_1m','_5m'));assert (K.creation_1m==K.creation_5m).all() and (K.redemption_1m==K.redemption_5m).all()
res=[]
for key,V in K.groupby(['panel','lag','capital','mode']):
 for arm in ['only_creation','half_no_creation','half_redemption']:
  a=V[f'{arm}_1m']-V.ret;b=V[f'{arm}_5m']-V.base;res.append(dict(panel=key[0],lag=key[1],capital=key[2],mode=key[3],policy=arm,dates=len(V),original_minute_base=V.ret.mean(),reset_5m_base=V.base.mean(),original_minute_delta=a.mean(),reset_5m_delta=b.mean(),original_trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,reset_trim3=np.sort(b)[:-3].mean() if len(b)>3 else np.nan,corr=a.corr(b) if a.std()>1e-10 and b.std()>1e-10 else np.nan))
K.to_csv(O/'minute_reset_paired.csv',index=False);pd.DataFrame(res).to_csv(O/'minute_reset_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(native_episodes=len(B),original_distinct_dates=B.date.nunique(),flow_pairs=len(J),matched_5m_paths=len(K),matched_5m_dates=K.date.nunique(),source_rows=len(A)),indent=2))
print(U.query("support=='common_support' and lag==2 and capital==50000 and mode=='jump' and period=='all'")[['panel','policy','dates','base','candidate','delta','trim3','fixed_start_delta_dollars']].round(5).to_string(index=False));print(pd.DataFrame(res).query("lag==2 and capital==50000 and mode=='jump' and policy=='only_creation'").round(5).to_string(index=False),flush=True)

