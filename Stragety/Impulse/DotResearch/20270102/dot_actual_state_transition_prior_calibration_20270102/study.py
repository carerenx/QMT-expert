from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_state_transition_prior_calibration_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_daily_state_transition_forecast_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='prior prequential OOT probabilities from report state transition. Fixed 60/120 prior matured daily windows, add intercept shift to each prior price/breadth/full logistic, matched baseline rolling empirical event frequency; no model reoptimizing, no future label. Respect horizon, same evaluation dates, early/recent/late and calendar block uncertainty. Dynamic base rates might correct drift but not necessarily improve returns.',method='for each target day use only earlier predicted days with calendar index+h<current and truth complete. Beta(1,1) smoothing empirical, current rolling logit adjustment = logit(empirical rate)-logit(mean prior probabilities); clamp after logit to finite. Min full window otherwise keep original model/annual climate. No trading.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
B=pd.read_csv(U/'daily_breadth_aggregate.csv');dates=B[B.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(dates)};A=pd.read_csv(P/'predictions.csv');rows=[]
def logit(x):x=np.clip(x,1e-5,1-1e-5);return np.log(x/(1-x))
def sigmoid(x):return 1/(1+np.exp(-np.clip(x,-35,35)))
def loss(y,p):p=np.clip(p,1e-6,1-1e-6);return -y*np.log(p)-(1-y)*np.log(1-p)
for (h,lab),Q in A.groupby(['h','label']):
 Q=Q.sort_values('date').reset_index(drop=True);ids=np.array([di[d] for d in Q.date]);Y=Q.truth.to_numpy()
 for w in [60,120]:
  for i,z in enumerate(Q.itertuples()):
   eligible=np.flatnonzero(ids+h<ids[i]);prior=eligible[-w:];ready=len(prior)==w;q0=float((Y[prior].sum()+1)/(len(prior)+2)) if ready else z.climate
   rec=dict(h=h,label=lab,date=z.date,window=w,ready=ready,truth=z.truth,climate=z.climate,rolling=q0)
   for nm in ['price','breadth','full']:
    p=getattr(z,nm);rec[nm]=p
    a=Q[nm].to_numpy()[prior].mean() if ready else p
    rec[nm+'_cal']=sigmoid(logit(p)+logit(q0)-logit(a)) if ready else p
   rows.append(rec)
T=pd.DataFrame(rows);T.to_csv(O/'predictions.csv',index=False);out=[];boots=[]
for (h,lab,w),W in T.groupby(['h','label','window']):
 for pe,Q in [('all',W),('ready',W[W.ready]),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
  if Q.empty:continue
  y=Q.truth.to_numpy();n=len(y)
  for nm in ['climate','rolling','price','price_cal','breadth','breadth_cal','full','full_cal']:
   p=Q[nm].to_numpy();base=Q[nm.replace('_cal','') if '_cal' in nm else 'price'].to_numpy();ll=loss(y,p);z=loss(y,base)-ll
   out.append(dict(h=h,label=lab,window=w,period=pe,model=nm,dates=n,ready=int(Q.ready.sum()),actual=y.mean(),prob=p.mean(),brier=((p-y)**2).mean(),logloss=ll.mean(),delta_own_or_price=z.mean()))
   if nm in ['rolling','price_cal','breadth_cal','full_cal'] and pe in ['all','recent','late'] and n>=20:
    rng=np.random.default_rng(20270102)
    for b in [20,60]:
     ii=((rng.integers(0,n,size=(5000,int(np.ceil(n/b))))[:,:,None]+np.arange(b))%n).reshape(5000,-1)[:,:n];v=z[ii].mean(1);boots.append(dict(h=h,label=lab,window=w,period=pe,model=nm,block=b,dates=n,delta=z.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(rows=len(T),source_sha=hashlib.sha256((P/'predictions.csv').read_bytes()).hexdigest()),indent=2));print(S[(S.period=='all')&(S.window==120)&S.model.isin(['rolling','price','price_cal','breadth_cal','full_cal'])].round(5).to_string(index=False),flush=True)

