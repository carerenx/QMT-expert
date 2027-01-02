from pathlib import Path
import json,hashlib,lzma,io
import numpy as np,pandas as pd
R=Path.cwd();O=R/'research/dot_dynamic_constituent_historical_status_transfer_20270102';P=R/'research/dot_dynamic_constituent_independent_hf_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102'
protocol=dict(scope='Post-run evaluation predeclared before full independent HF source completion. Only actual complete settled marked paths, strict exact vs one-tick sensitivity separate. Same-date/capital/cost matching original native true5m and corresponding actual integer ETF control from report278 (HS300 stock vs510300, ZZ500 stock vs510500, fixed state pool vs ETF counterpart). Same-date state-selected dynamic group vs equal both only when both groups quality, not pick best. Also budget interventions exact paired base and narrow half/residual, calendar block CI, trim top3 distinct dates, 2020/2022-23/2024-26. Coverage bias diagnostic compare original outcome of eligible vs all frozen dates/groups. Actual affordable seat quote diagnostic report302 vs simulated first seats, not guarantee. Different stocks same date not independent. Historical BaoStock daily ST flags restored; actual full daily/5m source completeness still limits eligibility. No promotion from subset or favorable one-tick.')
(O/'evaluation_protocol.json').write_text(json.dumps(protocol,indent=2))
V=pd.read_csv(O/'rounds.csv');J=V[V.settled&V.all_held_5m_marked].copy();A=J[J.policy=='base'].copy();assert not A[['date','group','capital','scenario','quality_mode']].duplicated().any()
E=pd.read_csv(O/'eligibility.csv');B=pd.read_csv(O/'native_same_date_pairs.csv');cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
p=D/'dot_native_pulse_integer_etf_control_20270102/reset_rounds.csv.manifest.json';m=json.loads(p.read_text());z=lzma.decompress(b''.join((p.parent/q['name']).read_bytes() for q in m['parts']));assert hashlib.sha256(z).hexdigest()==m['sha256'];T=pd.read_csv(io.BytesIO(z));T=T[T.settled].copy();T['group']=T.arm.astype(str).map({'300':'hs300','500':'zz500'});T=T[T.group.notna()];T=T[['date','group','capital','scenario','ret','marked_dd']].rename(columns={'ret':'etf_ret','marked_dd':'etf_dd'});X=B.merge(T,on=['date','group','capital','scenario'],how='inner',validate='many_to_one');X['delta_etf']=X.ret-X.etf_ret;X['delta_native']=X.ret-X.native_ret;X['dd_delta_native']=X.marked_dd-X.native_dd;X['dd_delta_etf']=X.marked_dd-X.etf_dd;X.to_csv(O/'benchmark_same_date.csv',index=False)
rows=[];ci=[]
for key,W in X.groupby(['quality_mode','capital','scenario','mode','group']):
 for period,Y in [('all',W),('2020',W[W.cohort=='2020_extra']),('2022_23',W[(W.date>='2022-01-01')&(W.date<'2024-01-01')]),('recent',W[W.date>='2024-01-01'])]:
  if Y.empty:continue
  for k in ['native','etf']:
   d=(Y.ret-Y[k+'_ret']).to_numpy();rows.append(dict(quality=key[0],capital=key[1],scenario=key[2],mode=key[3],group=key[4],period=period,benchmark=k,dates=len(Y),candidate=Y.ret.mean(),baseline=Y[k+'_ret'].mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,candidate_risk=Y.marked_dd.mean(),baseline_risk=Y[k+'_dd'].mean()))
   if len(Y)>=8:
    G=pd.DataFrame({'b':Y.date.map(di)//60,'d':d}).groupby('b').d.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);v=G[rng.integers(0,len(G),(10000,len(G)))].sum(1);v=v[:,0]/v[:,1];ci.append(dict(quality=key[0],capital=key[1],scenario=key[2],mode=key[3],group=key[4],period=period,benchmark=k,dates=len(Y),blocks=len(G),delta=d.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
pd.DataFrame(rows).to_csv(O/'benchmark_summary.csv',index=False);pd.DataFrame(ci).to_csv(O/'benchmark_block_ci.csv',index=False)
# Both dynamic groups paired on same dates; frozen selector vs equal groups, never oracle best.
res=[]
for key,W in X.groupby(['quality_mode','date','mode','capital','scenario']):
 if set(W.group)!=set(['hs300','zz500']):continue
 U=W.set_index('group');s=U.state_pool.iloc[0];assert s in U.index and U.state_pool.nunique()==1
 res.append(dict(quality=key[0],date=key[1],mode=key[2],capital=key[3],scenario=key[4],selected=s,selected_ret=U.loc[s,'ret'],equal_groups=U.ret.mean(),native=U.native_ret.mean(),selected_etf=U.loc[s,'etf_ret'],delta=U.loc[s,'ret']-U.ret.mean(),delta_native=U.loc[s,'ret']-U.native_ret.mean(),delta_etf=U.loc[s,'ret']-U.loc[s,'etf_ret']))
Z=pd.DataFrame(res,columns=['quality','date','mode','capital','scenario','selected','selected_ret','equal_groups','native','selected_etf','delta','delta_native','delta_etf']);Z.to_csv(O/'state_pool_pairs.csv',index=False)
rows=[]
for key,W in Z.groupby(['quality','mode','capital','scenario']):
 d=W.delta.to_numpy();rows.append(dict(quality=key[0],mode=key[1],capital=key[2],scenario=key[3],dates=len(W),selected=W.selected_ret.mean(),equal_groups=W.equal_groups.mean(),native=W.native.mean(),selected_etf=W.selected_etf.mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan))
pd.DataFrame(rows).to_csv(O/'state_pool_summary.csv',index=False)
# Source coverage bias diagnostics on all frozen original reset native returns (reported for all, not just eligible stock groups).
B0=[]
for co,fn in [('2020_extra','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old_exact','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv')]:
 a=pd.read_csv(D/fn);a['cohort']=co;B0.append(a)
Y=E.merge(pd.concat(B0)[['date','capital','scenario','ret']],on='date');c=[]
for key,W in Y.groupby(['group','capital','scenario','mode']):
 for label,V in [('all',W),('strict',W[W.primary_eligible]),('tick',W[W.tick_eligible]),('excluded_strict',W[~W.primary_eligible])]:
  if len(V):c.append(dict(group=key[0],capital=key[1],scenario=key[2],mode=key[3],scope=label,dates=len(V),native_return=V.ret.mean()))
pd.DataFrame(c).to_csv(O/'coverage_bias.csv',index=False)
# Capital feasibility prediction vs actual first-seat counts; same frozen target and initial budget.
L=pd.read_csv(R/'research/dot_dynamic_constituent_lot_feasibility_20270102/event_thresholds.csv').query("policy=='base'");K=A.merge(L[['date','group','min_1','min_3','min_5','seats_20000','seats_30000','seats_50000']],on=['date','group'],how='left');K['predicted_seats']=[getattr(x,'seats_'+str(x.capital)) for x in K.itertuples()];K['actual_minus_predicted']=K.firstseats-K.predicted_seats;K.to_csv(O/'affordability_actual.csv',index=False)
(O/'evaluation_result.json').write_text(json.dumps(dict(benchmark_pairs=len(X),strict_dates=X[X.quality_mode=='strict'].date.nunique(),tick_dates=X[X.quality_mode=='tick'].date.nunique(),both_pool_pairs=len(Z),paired_budget_paths=len(J),capital_feasibility_pairs=len(K)),indent=2));print((O/'evaluation_result.json').read_text());print(pd.DataFrame(rows).head(10).to_string(index=False),flush=True)

