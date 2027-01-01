from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_etf_new_time_20270102';O=R/'dot_etf_daily_regime_20270102';O.mkdir(exist_ok=True)
s=(SRC/'study.py').read_text(encoding='utf8').split("common=pd.DatetimeIndex")[0];exec(compile(s,'verified_daily_reader','exec'),globals());O=R/'dot_etf_daily_regime_20270102'
common=pd.DatetimeIndex(sorted(set.intersection(*(set(x.index) for x in F.values()))));codes=sorted(F);b=codes.index('510300')
close=pd.DataFrame({c:F[c].adj for c in codes}).reindex(common);op=pd.DataFrame({c:F[c].adj_open for c in codes}).reindex(common);liq=pd.DataFrame({c:F[c].liq for c in codes}).reindex(common)
r60=close.pct_change(60);sig=np.log(close).diff().rolling(20).std();ret=op.shift(-1)/op-1
state=[];targets=[];valid=[]
for j,d in enumerate(common):
 if j<61 or j>=len(common)-1:continue
 r=r60.iloc[j-1].to_numpy();v=sig.iloc[j-1].to_numpy()
 # prior day liquidity field already lagged; today's open cannot know its daily volume
 q=(liq.iloc[j-1].to_numpy()>=1e8)&np.isfinite(r)&np.isfinite(v)&(v>0)
 if q.sum()<5:continue
 broad='bull' if r[b]>0 and (r>0).sum()>=5 else 'bear' if r[b]<0 and (r>0).sum()<=2 else 'mixed'
 e=1 if broad=='bull' else 0 if broad=='bear' else .5; inv=np.where(q,1/v,0);inv/=inv.sum();equal=q/q.sum()
 order=sorted(np.flatnonzero(q),key=lambda k:(-r[k]/v[k],codes[k]));top=np.zeros(len(codes));top[order[:2]]=inv[order[:2]];top/=top.sum()
 base=np.zeros(len(codes));base[b]=1
 alloc={'dynamic_risk':inv*e,'dynamic_equal':equal*e,'dynamic_top':top*e if broad=='bull' else inv*e,'matched_base':base*e,'fixed_risk':inv,'static_half':inv*.5,'trend_base':base*int(r[b]>0),'base':base}
 state.append(dict(j=j,date=str(d.date()),signal=str(common[j-1].date()),state=broad,breadth=int((r>0).sum()),etf_r60=r[b],exposure=e,eligible=int(q.sum())))
 valid.append(j)
 for k,w in alloc.items():
  assert (w>=0).all() and w.sum()<=1+1e-9
  targets.append(dict(j=j,date=str(d.date()),policy=k,**{c:float(w[i]) for i,c in enumerate(codes)}))
S=pd.DataFrame(state);T=pd.DataFrame(targets);S.to_csv(O/'states.csv',index=False);T.to_csv(O/'target_weights.csv',index=False)
ret0=ret.to_numpy();rows=[]
for clock in [0,2]:
 for cost in [.001,.002]:
  for name,tab in T.groupby('policy'):
   W=tab.set_index('j')[codes];w=np.zeros(len(codes));cash=1.;nav=1.
   for j in valid:
    d=str(common[j].date());turn=0.
    if (j-valid[0]-clock)%5==0:
     target=W.loc[j].to_numpy();turn=np.abs(target-w).sum();fees=turn*cost;nav*=1-fees;w=target.copy();cash=1-w.sum()
    else:fees=0.
    g=1+np.dot(w,ret0[j]);net=(1-fees)*g-1;nav*=g
    exp=w.sum();w=w*(1+ret0[j])/g;cash=cash/g;assert abs(w.sum()+cash-1)<1e-8
    rows.append(dict(clock=clock,cost=cost,policy=name,date=d,j=j,ret=net,nav=nav,exposure=exp,turn=turn,state=S.set_index('j').loc[j,'state']))
P=pd.DataFrame(rows);P.to_csv(O/'daily_paths.csv',index=False)
out=[]
for (clock,cost,pol),Z in P.groupby(['clock','cost','policy']):
 for per,V in [('early',Z[Z.date<'2024-01-01']),('old_recent',Z[(Z.date>='2024-01-01')&(Z.date<='2026-08-20')]),('new',Z[Z.date>'2026-08-20']),('all',Z)]:
  if V.empty:continue
  rr=V.ret.to_numpy();nav=np.r_[1,np.cumprod(1+rr)];n=len(V)
  # match same clock/cost and dates. Use realized average exposure in period as descriptive control.
  B=P[(P.clock==clock)&(P.cost==cost)&(P.policy=='matched_base')].set_index('date').loc[V.date];br=B.ret.to_numpy()
  out.append(dict(clock=clock,cost=cost,policy=pol,period=per,n=n,total=nav[-1]-1,annual=(nav[-1]**(252/n)-1) if n>=252 else np.nan,dd=(nav/np.maximum.accumulate(nav)-1).min(),vol=np.std(rr,ddof=1)*np.sqrt(252),mean_exp=V.exposure.mean(),turn=V.turn.sum(),alpha=(rr-br).mean(),trim3=np.sort(rr-br)[:-3].mean() if n>3 else np.nan))
A=pd.DataFrame(out);A.to_csv(O/'summary.csv',index=False)
print(A.query("cost==.001 and policy in ['dynamic_risk','dynamic_top','matched_base','fixed_risk','base']").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(A.query("cost==.002 and period=='new'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(states=S.state.value_counts().to_dict(),new_dates=int((S.date>'2026-08-20').sum()),paths=len(P),baseline_data='dot_etf_new_time_20270102')),encoding='utf8')
