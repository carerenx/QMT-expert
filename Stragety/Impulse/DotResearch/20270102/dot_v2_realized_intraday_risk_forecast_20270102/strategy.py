"""Study541: actually observed intraday realized volatility forecasts, not trading alpha."""
from pathlib import Path
import argparse, importlib.util, json
import numpy as np,pandas as pd
CODES=("510300","510500")
STEP=20
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def features(A,cl,bars,q,base):
 idx=A.index
 qs=pd.Series(q[CODES[0]]&q[CODES[1]],index=idx)
 prev=qs.shift(1,fill_value=False)
 lr=np.log(A).diff()
 raw={};ok=qs&prev
 for c in CODES:
  z=bars[c];ref=cl[c].to_numpy()/np.exp(lr[c].to_numpy())
  pts=np.c_[ref,z[:,0,0],z[:,:,3]]
  valid=np.isfinite(pts).all(1)&(pts>0).all(1)&(abs(pts[:,-1]-cl[c].to_numpy())<=.0011)
  ok&=valid
  raw[c]=pts
 def measure(k):
  # Index0 ex-date-adjusted reference,1 opening,2..49 successive 5m closes.
  i=np.r_[0,1,np.arange(1+k,50,k)]
  assert i[-1]==49 and len(i)==2+48//k
  rr=[raw[c][:,i[1:]]/raw[c][:,i[:-1]]-1 for c in CODES]
  p=np.log1p((rr[0]+rr[1])/2)
  v=pd.Series(np.square(p).sum(1),index=idx).where(ok)
  assert (v.dropna()>=0).all()
  return v
 # Fixed 5/15m estimators both include overnight and lunch-gap changes exactly once.
 r5,r15=measure(1),measure(3)
 # Causal EWMA, minimum 55 verified observations in 60 and valid latest observation.
 quality=r5.notna().rolling(60,min_periods=60).sum()>=55
 V={}
 for name,r in [('rv5',r5),('rv15',r15)]:
  V[name]=np.sqrt(r.ewm(alpha=.06,min_periods=55,adjust=False,ignore_na=True).mean()*244).where(quality&ok)
 V['rv_blend']=np.sqrt((V['rv5']**2+V['rv15']**2)/2)
 o=pd.DataFrame({c:bars[c][:,0,0] for c in CODES},index=idx)
 for c in CODES:
  assert np.allclose(o[c],raw[c][:,1],equal_nan=True)
 # Prior actual study535 forecast comparison, same formula independent of RV calculation.
 OH={c:pd.DataFrame(dict(open=bars[c][:,0,0],high=bars[c][:,:,1].max(1),low=bars[c][:,:,2].min(1),close=cl[c]),index=idx) for c in CODES}
 b=base.feat(A,OH,{c:pd.Series(q[c],index=idx) for c in CODES})
 F=pd.concat([b,pd.DataFrame(V,index=idx)],axis=1)
 return F,pd.DataFrame(dict(rv5=r5,rv15=r15,valid=ok,quality=quality),index=idx)
def evaluate(F,target):
 z=F.assign(target=target);good=z.notna().all(1)&(z>0).all(1);start=int(np.flatnonzero(good)[0]);R=[];D=[]
 for off in range(20):
  pos=np.arange(start+off,len(z),20);d=z.iloc[pos].loc[good.iloc[pos]].copy()
  assert len(d)>40
  for win,g in [('all',d),('early',d[d.index<'2024-01-01']),('late',d[d.index>='2024-01-01'])]:
   ref=(np.log(g.ewma)-np.log(g.target))**2
   for p in F.columns:
    err=(np.log(g[p])-np.log(g.target))**2;v=(ref-err).to_numpy();n=len(v)
    rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n]
    R.append(dict(offset=off,window=win,policy=p,n=n,msle=err.mean(),gain_vs_ewma=v.mean(),calibration=(g[p]/g.target).median(),ci_lo=np.quantile(v[ix].mean(1),.025),trim3=np.sort(v)[:-min(3,n)].mean() if n>3 else np.nan))
    D.extend(dict(offset=off,window=win,policy=p,date=dt,forecast=row[p],realized=row.target) for dt,row in g.iterrows())
 return pd.DataFrame(R),pd.DataFrame(D),good
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 base=module(r/"dot_v2_range_risk_forecast_20270102"/"strategy.py")
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py")
 cl,A,bars,ac,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);A=A[list(CODES)];cl=cl[list(CODES)]
 F,Q=features(A,cl,bars,q,base)
 # Mutating future prices, bar OHLC and source-valid flags cannot affect prefix.
 cut=500;A2=A.copy();A2.iloc[cut:]*=2;cl2=cl.copy();cl2.iloc[cut:]*=2
 b2={c:bars[c].copy() for c in CODES};q2={c:q[c].copy() for c in CODES}
 for c in CODES:b2[c][cut:,:,:4]*=2;q2[c][cut:]=False
 F2,Q2=features(A2,cl2,b2,q2,base);pd.testing.assert_frame_equal(F.iloc[:cut],F2.iloc[:cut]);pd.testing.assert_frame_equal(Q.iloc[:cut],Q2.iloc[:cut])
 prior=pd.read_csv(r/"dot_v2_range_risk_forecast_20270102"/"recent_actual_ohlc_forecasts_local.csv",index_col=0)
 pd.testing.assert_frame_equal(F[prior.columns],prior,check_exact=False,atol=1e-12,rtol=1e-12,check_names=False)
 l=np.log1p(A.pct_change().mean(axis=1,skipna=False));target=l.rolling(20,min_periods=20).std().shift(-20)*np.sqrt(244)
 T,D,good=evaluate(F,target);Q["common_eval"]=good
 T.to_csv(o/"phase_results.csv",index=False);D.to_csv(o/"decisions.csv",index=False);F.to_csv(o/"forecasts_local.csv");Q.to_csv(o/"quality_local.csv")
 S=[]
 for key,g in T.groupby(["window","policy"]):
  S.append(dict(zip(["window","policy"],key))|dict(n=int(g.n.sum()),median_msle=g.msle.median(),median_gain=g.gain_vs_ewma.median(),median_calibration=g.calibration.median(),positive=int((g.gain_vs_ewma>0).sum()),ci_positive=int((g.ci_lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False)
 proof=dict(days=len(F),joint_strict_days=int(Q.valid.sum()),quality_days=int(Q.quality.sum()),common_eval_days=int(good.sum()),phases=20,phase_results=len(T),forecast_comparisons=len(D),prior535_exact_rows=len(prior),prefix_mutation=True,actual_5min=True,forecast_not_trade=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S.round(5).to_string(index=False))
if __name__=="__main__":main()
