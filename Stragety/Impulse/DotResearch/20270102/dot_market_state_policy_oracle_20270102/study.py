from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_market_state_policy_oracle_20270102';O.mkdir(exist_ok=True)
protocol=dict(purpose='separate whether regime has conditional opportunity from whether deployable past-only policy can learn it. Hindsight oracle explicitly nontradable, not alpha claim.',sample='actual weekly group paths 5/10/20, same complete dates across price, transition, HMM, derivative (2022+), group returns averaged by date/state; all clocks separate; cutoff 2024-01-01 with last possible exit +5 actual trading dates strictly prior; test 2024–26, new Aug-Dec separate.',arms='highvol, lowvol, reversal5, momentum20, lowturn, ETF, cash. static best trained mean; state best trained mean shrink 20 dates toward unconditional; if <10 dates fallback static. No tuning. Oracle choose max realized test mean by state just capacity diagnostic.',statistics='date-level paired mean, trim top3, chronological early/recent conditional arm rank agreement; no treating groups as independent dates.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
P=pd.read_csv(R/'dot_weekly_state_transition_20270102/paths.csv');keys=['h','clock','w','date','entry','exit','group','state','transition'];M=P.pivot(index=keys,columns='policy',values='net').reset_index().merge(P.groupby(keys).etf.first().reset_index(),validate='one_to_one');M['cash']=0.
H=pd.read_csv(R/'dot_filtered_market_regime_hmm_20270102/filtered_daily.csv')[['date','state']].rename(columns={'state':'hmm'})
D=pd.read_csv(R/'dot_derivatives_weekly_state_policy_20270102/state_dates.csv')[['date','deriv_state']];assert D.date.is_unique;M=M.merge(H,on='date',how='inner',validate='many_to_one').merge(D,on='date',how='inner',validate='many_to_one')
M['combined']=M.state+'|'+M.deriv_state;cal=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz')['dates']));M['avail']=pd.to_datetime(M.exit).map(lambda x:cal[min(cal.get_loc(x)+5,len(cal)-1)]);cut=pd.Timestamp('2024-01-01')
arms=['highvol','lowvol','reversal5','momentum20','lowturn','etf','cash'];labels=['state','transition','hmm','deriv_state','combined'];out=[];choices=[];stability=[]
def avg(Q,cols):return Q.groupby(['date']+cols)[arms].mean().reset_index()
def trained(tr,lab):
 b=tr.groupby('date')[arms].mean().mean();base=str(b.idxmax());m={}
 for k,Z in tr.groupby(lab):
  v=Z.groupby('date')[arms].mean();n=len(v);w=n/(n+20);score=w*v.mean()+(1-w)*b;pick=str(score.idxmax()) if n>=10 else base;m[k]=(pick,n)
 return base,m
for (h,c),X in M.groupby(['h','clock']):
 tr=X[(X.date<'2024-01-01')&(X.avail<cut)];te=X[X.date>='2024-01-01'];assert not tr.empty and not te.empty
 for lab in labels:
  base,m=trained(tr,lab);Z=te.copy();Z['static']=Z[base];Z['learned']=[z[m.get(z[lab],(base,0))[0]] for z in Z.to_dict('records')]
  # Test-window oracle: intentionally uses its own realized outcome. Equal per date within state, never a candidate for deployment.
  oracle={k:str(W.groupby('date')[arms].mean().mean().idxmax()) for k,W in te.groupby(lab)};obest=str(te.groupby('date')[arms].mean().mean().idxmax());Z['oracle_state']=[z[oracle[z[lab]]] for z in Z.to_dict('records')];Z['oracle_static']=Z[obest]
  for k,W in te.groupby(lab):
   a=tr[tr[lab]==k].groupby('date')[arms].mean().mean();b=W.groupby('date')[arms].mean().mean();n=int(tr.loc[tr[lab]==k,'date'].nunique());m0=m.get(k,(base,0));rho=float(a.rank().corr(b.rank())) if n>=5 else np.nan;stability.append(dict(h=h,clock=c,label=lab,state=k,train_dates=n,test_dates=W.date.nunique(),train_best=str(a.idxmax()) if n else '',learned=m0[0],test_hindsight_best=oracle[k],rank_corr=rho))
  for period,W in [('test',Z),('late',Z[Z.date>'2026-08-06'])]:
   if W.empty:continue
   V=W.groupby('date')[['static','learned','oracle_state','oracle_static','etf','cash']].mean();delta=V.learned-V.static;orac=V.oracle_state-V.oracle_static
   out.append(dict(h=h,clock=c,label=lab,period=period,train_dates=tr.date.nunique(),dates=len(V),trained_static=base,learned=V.learned.mean(),static=V.static.mean(),delta=delta.mean(),delta_trim3=np.sort(delta)[:-3].mean() if len(V)>3 else np.nan,oracle_state=V.oracle_state.mean(),oracle_static=V.oracle_static.mean(),oracle_capacity=orac.mean(),etf=V.etf.mean(),cash=0.))
  for k,(v,n) in m.items():choices.append(dict(h=h,clock=c,label=lab,state=k,train_dates=n,learned_arm=v,static=base))
P0=pd.DataFrame(out);P0.to_csv(O/'summary.csv',index=False);pd.DataFrame(choices).to_csv(O/'training_choices.csv',index=False);pd.DataFrame(stability).to_csv(O/'state_arm_stability.csv',index=False);(O/'result.json').write_text(json.dumps(dict(common_dates=M.date.nunique(),group_rows=len(M),models=len(labels),method='oracle is a diagnostic upper-bound style hindsight comparison; no deployable inference'),indent=2));print(P0[(P0.period=='test')].round(4).to_string(index=False),flush=True)

