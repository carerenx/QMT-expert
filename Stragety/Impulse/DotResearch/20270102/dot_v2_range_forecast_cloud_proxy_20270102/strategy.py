"""Study536: same frozen 535 forecasts using one-vendor daily OHLC proxy while actual minute computer offline."""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd
CODES=("510300","510500")
STEP=20
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def feat(A,OH,Q):
 lr=np.log(A[list(CODES)]).diff();port=np.log1p(A[list(CODES)].pct_change().mean(axis=1,skipna=False));close=port.rolling(60,min_periods=60).std()*np.sqrt(244);ew=np.sqrt(port.pow(2).ewm(alpha=.06,adjust=False,min_periods=60).mean()*244)
 qs=pd.Series(True,index=A.index)
 for c in CODES:qs&=Q[c]
 qs&=qs.shift(1,fill_value=False)
 V={};k=.34/(1.34+61/59)
 for c in CODES:
  w=OH[c].loc[A.index];o,h,l,cl=[w[col].astype(float) for col in ("open","high","low","close")];ref=cl/np.exp(lr[c]);ok=qs&(o>0)&(h>=pd.concat([o,cl],axis=1).max(axis=1))&(l<=pd.concat([o,cl],axis=1).min(axis=1))&(l>0)&(cl>0)&(ref>0)
  overnight=np.log(o/ref).where(ok);oc=np.log(cl/o).where(ok);rs=(np.log(h/o)*np.log(h/cl)+np.log(l/o)*np.log(l/cl)).where(ok)
  assert (rs.dropna()>=-1e-12).all()
  V[c]=overnight.rolling(60,min_periods=55).var()+k*oc.rolling(60,min_periods=55).var()+(1-k)*rs.rolling(60,min_periods=55).mean()
 corr=lr[CODES[0]].where(qs).rolling(60,min_periods=55).corr(lr[CODES[1]].where(qs));a,b=V[CODES[0]],V[CODES[1]]
 yz=np.sqrt((a+b+2*corr*np.sqrt(a*b)).clip(lower=0)*244/4)
 return pd.DataFrame(dict(close60=close,ewma=ew,yz=yz),index=A.index)
def inputs(root):
 a=pd.read_csv(root/"actions_parsed.csv",dtype={"code":str});e=pd.read_csv(root/"actions_effective.csv",dtype={"code":str});d={c:pd.read_csv(root/(c+"_daily.csv")).set_index("date") for c in CODES};idx=d["510300"].index
 assert set(idx)-set(d["510500"].index)=={"2015-04-13","2015-04-14"} and not (set(d["510500"].index)-set(idx))
 actions={};A={}
 for c in CODES:
  w=d[c].reindex(idx);w["volume"]=w.volume_lot.fillna(0)*100
  for k in ("open","close","high","low"):w[k]=w[k].ffill()
  ac={}
  for x in a[(a.code==c)&(a.date>="2015-01-01")&(a.date<="2026-12-31")].itertuples():
   eff=e[(e.code==c)&(e.reported==x.date)]
   dt=eff.iloc[0].effective if len(eff) else x.date;split=float(eff.iloc[0].split if len(eff) else x.split)
   if c=="510500" and x.date=="2015-04-14":dt="2015-04-15"
   assert dt in idx;ac[dt]=(float(x.cash),split,str(x.payment))
  close=w.close.to_numpy();ref=(np.r_[close[0],close[:-1]]-np.array([ac.get(dt,(0,1,""))[0] for dt in idx]))/np.array([ac.get(dt,(0,1,""))[1] for dt in idx]);assert (ref>0).all()
  adj=np.cumprod(close/ref);assert np.max(abs(np.diff(np.log(adj))))<.25
  A[c]=adj;d[c]=w;actions[c]=ac
 return d,pd.DataFrame(A,index=idx),actions
def raw_sources(r,o):
 d,A,ac=inputs(r);R=[]
 for source,period in (("older_one_vendor_proxy",A.index<"2020-01-01"),("recent_one_vendor_daily",A.index>="2020-01-01")):
  B=A.loc[period];OH={c:d[c].loc[B.index] for c in CODES};Q={c:OH[c].volume>0 for c in CODES};R.append((source,B,OH,Q))
 return R
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;R=[];T=[]
 for source,A,OH,Q in raw_sources(r,o):
  F=feat(A,OH,Q);cut=500;A2=A.copy();A2.iloc[cut:]*=2;pd.testing.assert_frame_equal(F.iloc[:cut],feat(A2,OH,Q).iloc[:cut]);F.to_csv(o/(source+"_forecasts_local.csv"))
  l=np.log1p(A.pct_change().mean(axis=1,skipna=False));target=l.rolling(20,min_periods=20).std().shift(-20)*np.sqrt(244);z=F.assign(target=target);valid=(z>0).all(axis=1)&z.notna().all(axis=1);start=int(np.flatnonzero(valid)[0])
  for off in range(STEP):
   pos=np.arange(start+off,len(z),STEP);d=z.iloc[pos].loc[valid.iloc[pos]].copy();assert len(d)>30
   for win,g in (("all",d),("early",d[d.index<("2017-01-01" if source=="older_one_vendor_proxy" else "2024-01-01")]),("late",d[d.index>=("2017-01-01" if source=="older_one_vendor_proxy" else "2024-01-01")])):
    for policy in ("close60","ewma","yz"):
     err=(np.log(g[policy])-np.log(g.target))**2;ref=(np.log(g.close60)-np.log(g.target))**2;delta=ref-err;v=delta.to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];b=v[ix].mean(axis=1);T.append(dict(source=source,offset=off,window=win,policy=policy,n=n,msle=float(err.mean()),gain=float(delta.mean()),calibration=float((g[policy]/g.target).median()),ci_lo=float(np.quantile(b,.025)),trim3=float(np.sort(v)[:-min(3,n)].mean()) if n>3 else np.nan))
     for dt,row in g.iterrows():R.append(dict(source=source,offset=off,window=win,policy=policy,date=dt,forecast=float(row[policy]),realized=float(row.target)))
 T=pd.DataFrame(T);D=pd.DataFrame(R);T.to_csv(o/"phase_results.csv",index=False);D.to_csv(o/"decisions.csv",index=False);S=[]
 for key,g in T.groupby(["source","window","policy"]):S.append(dict(zip(["source","window","policy"],key))|dict(n=int(g.n.sum()),median_msle=g.msle.median(),median_gain=g.gain.median(),median_calibration=g.calibration.median(),positive=int((g.gain>0).sum()),ci_positive=int((g.ci_lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(phases=20,phase_results=len(T),forecast_comparisons=len(D),prefix_future_mutation=True,quality_mask=True,actual_recent_ohlc=False,one_vendor_daily_ohlc=True,actual_replay_pending_535=True,forecast_not_trade=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[S.window=="all"].round(4).to_string(index=False))
if __name__=="__main__":main()

