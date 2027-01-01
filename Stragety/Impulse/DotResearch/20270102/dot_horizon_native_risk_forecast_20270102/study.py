from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_horizon_native_risk_forecast_20270102';O.mkdir(exist_ok=True);P=R/'dot_cffex_spot_index_source_20270102'
S=pd.read_csv(P/'spot_daily.csv',parse_dates=['date'],dtype={'code':str});S=S[S.code=='sh.000300'].set_index('date').sort_index();assert len(S)==1697
r=np.log(S.close/S.preclose);D=pd.DataFrame(index=S.index)
for w in [5,20,60]:D['rv'+str(w)]=r.pow(2).rolling(w).mean()*242
base=['rv5','rv20','rv60'];sigma0=float(np.sqrt(D.loc[:'2020-12-31','rv20']).median());assert .05<sigma0<.4
protocol=dict(target='actual index next 3 and 12 trading sessions realized annualized variance; exact label end and annual frozen training cutoff',calibration='past QLIKE-optimal multiplier, no tuning; fixed target volatility 2020 median past20 annual vol',budget='at first native jump/dip, previous actual trading-day forecast only. factor min(1,sigma0/sqrt(forecast)); no leverage; frozen for full pulse and existing refill. Prior 2021 neutral, since OOT 2022.',comparator='trailing20 same target, prospective constant per year computed from training factors, and unaltered strategy')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
def fit(tr,te):
 X=np.log(tr[base].to_numpy(float));Y=np.log(tr.target.to_numpy());mu=X.mean(0);sd=X.std(0);sd[sd<1e-8]=1;X=np.column_stack([np.ones(len(X)),(X-mu)/sd]);g=np.diag(np.r_[0.,np.ones(X.shape[1]-1)]);beta=np.linalg.solve(X.T@X+g,X.T@Y);pred=lambda x:np.exp(np.column_stack([np.ones(len(x)),(np.log(x[base].to_numpy(float))-mu)/sd])@beta);a=pred(tr);b=pred(te);c=float(np.mean(tr.target.to_numpy()/a));return a*c,b*c,c
rows=[];cal=[]
for h in [3,12]:
 X=D.copy();X['target']=r.pow(2).rolling(h).mean().shift(-h)*242;X['label_end']=X.index.to_series().shift(-h);X=X[np.isfinite(X[base].to_numpy()).all(1)].copy()
 for year in range(2022,2027):
  cutoff=pd.Timestamp(f'{year}-01-01');tr=X[(X.index<cutoff)&(X.label_end<cutoff)&(X.target>0)];te=X[X.index.year==year];a,b,c=fit(tr,te);factor=lambda p:np.minimum(1.,sigma0/np.sqrt(p));mean=float(factor(a).mean());cal.append(dict(horizon=h,year=year,train=len(tr),last_label=str(tr.label_end.max().date()),scale=c,mean_train_factor=mean,target_sigma=sigma0))
  for dt,y,p,q in zip(te.index,te.target,b,te.rv20):rows.append(dict(date=str(dt.date()),horizon=h,year=year,actual=y,har=p,trailing=q,har_factor=float(factor(p)),trailing_factor=float(factor(q)),prospective_constant=mean))
F=pd.DataFrame(rows);F.to_csv(O/'forecast_daily.csv',index=False);pd.DataFrame(cal).to_csv(O/'calibration.csv',index=False);out=[]
for (h,),X in F.groupby(['horizon']):
 for per,Y in [('all',X),('early',X[X.year<2024]),('recent',X[(X.year>=2024)&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]+[(str(y),X[X.year==y]) for y in range(2022,2027)]:
  Y=Y[Y.actual.notna()&(Y.actual>0)]
  for k in ['har','trailing']:
   a=Y.actual/Y[k];out.append(dict(horizon=h,period=per,model=k,dates=len(Y),qlike=(a-np.log(a)-1).mean(),vol_mae=abs(np.sqrt(Y.actual)-np.sqrt(Y[k])).mean(),mean_factor=Y[k+'_factor'].mean()))
A=pd.DataFrame(out);A.to_csv(O/'summary.csv',index=False)
B=[]
for h,X in F[F.actual.notna()&(F.actual>0)].groupby('horizon'):
 a=X.actual/X.trailing;b=X.actual/X.har;delta=(a-np.log(a)-1)-(b-np.log(b)-1);n=len(delta);rng=np.random.default_rng(20270102)
 for k in [20,60]:
  ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/k))))[:,:,None]+np.arange(k))%n).reshape(5000,-1)[:,:n];v=delta.to_numpy()[ix].mean(1);B.append(dict(horizon=h,block=k,n=n,delta=delta.mean(),lo=float(np.quantile(v,.025)),hi=float(np.quantile(v,.975))))
pd.DataFrame(B).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(days=len(D),forecasts=len(F),target_sigma=sigma0,source_sha=hashlib.sha256((P/'spot_daily.csv').read_bytes()).hexdigest()),indent=2));print(A[A.period.isin(['all','late'])].round(5).to_string(index=False));print(pd.DataFrame(B).round(5).to_string(index=False),flush=True)

