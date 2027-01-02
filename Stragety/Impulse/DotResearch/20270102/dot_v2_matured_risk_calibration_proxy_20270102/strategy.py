"""Study538: rolling matured nonoverlap risk-forecast calibration."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
def calc(g,dates):
 g=g.sort_values("date").copy();loc=dates.get_indexer(g.date);assert (loc>=0).all() and (loc+20<len(dates)).all() and len(set(loc))==len(loc)
 end=loc+20;g["target_end"]=dates[end];cor=[];n=[];last=[]
 for i in range(len(g)):
  j=np.flatnonzero((end<=loc[i])&(np.arange(len(g))<i))[-12:];assert (end[j]<=loc[i]).all()
  n.append(len(j));last.append(dates[end[j[-1]]] if len(j) else "")
  if len(j)<6:cor.append(np.nan)
  else:cor.append(np.clip(np.median(g.realized.iloc[j]/g.forecast.iloc[j]),.5,2.))
 g["ratio"]=cor;g["matured_n"]=n;g["last_label_end"]=last;g["calibrated"]=g.forecast*g.ratio
 assert (g.loc[g.matured_n>=6,"last_label_end"]<=g.loc[g.matured_n>=6,"date"]).all()
 return g
def main():
 p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--daily",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;x=pd.read_csv(a.input);x=x[x.window=="all"]
 dates=pd.Index(pd.read_csv(a.daily/"510300_daily.csv").date);assert dates.is_unique and dates.is_monotonic_increasing
 R=[];T=[]
 for (source,off,policy),g in x.groupby(["source","offset","policy"]):
  d=dates[dates<"2020-01-01"] if source.startswith("older") else dates[dates>="2020-01-01"]
  z=calc(g,d);g2=g.sort_values("date").copy();cut=len(g2)//2;g2.iloc[cut:,g2.columns.get_loc("realized")]*=10;z2=calc(g2,d);pd.testing.assert_series_equal(z.ratio.iloc[:cut],z2.ratio.iloc[:cut])
  e=z[z.ratio.notna()].copy();R.append(z);split="2017-01-01" if source.startswith("older") else "2024-01-01"
  for win,q in (("all",e),("early",e[e.date<split]),("late",e[e.date>=split])):
   if len(q)<4:continue
   raw=(np.log(q.forecast)-np.log(q.realized))**2;adj=(np.log(q.calibrated)-np.log(q.realized))**2;v=(raw-adj).to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];boot=v[ix].mean(1)
   T.append(dict(source=source,offset=off,policy=policy,window=win,n=n,raw_msle=raw.mean(),calibrated_msle=adj.mean(),gain=v.mean(),raw_ratio=(q.forecast/q.realized).median(),calibrated_ratio=(q.calibrated/q.realized).median(),ci_lo=np.quantile(boot,.025),trim3=np.sort(v)[:-3].mean()))
 R=pd.concat(R,ignore_index=True);T=pd.DataFrame(T);S=[]
 for key,g in T.groupby(["source","window","policy"]):
  S.append(dict(zip(["source","window","policy"],key))|dict(phases=len(g),n=g.n.sum(),raw_msle=g.raw_msle.median(),calibrated_msle=g.calibrated_msle.median(),gain=g.gain.median(),raw_ratio=g.raw_ratio.median(),calibrated_ratio=g.calibrated_ratio.median(),positive=int((g.gain>0).sum()),ci_positive=int((g.ci_lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 S=pd.DataFrame(S);R.to_csv(o/"predictions.csv",index=False);T.to_csv(o/"phase_results.csv",index=False);S.to_csv(o/"summary.csv",index=False);proof=dict(predictions=len(R),eligible=int(R.ratio.notna().sum()),prefix_future_mutation=True,explicit_maturity=True,exploratory=True,source_sha=hashlib.sha256(a.input.read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[S.window=="all"].round(4).to_string(index=False))
if __name__=="__main__":main()

