"""Study545: paired index relative-volatility and portfolio-risk forecasts."""
from pathlib import Path
import argparse,importlib.util,json
import numpy as np,pandas as pd
from itertools import combinations
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def gen(a,b,fa,fb):
 la=np.log(a).diff();lb=np.log(b).diff();l=np.log1p(pd.concat([a,b],axis=1).pct_change().mean(axis=1,skipna=False))
 ew=lambda x:x.ewm(alpha=.06,adjust=False,min_periods=60).mean()
 v1,v2,cv=ew(la.pow(2)),ew(lb.pow(2)),ew(la*lb)
 corr=(cv/np.sqrt(v1*v2)).clip(-1,1);assert corr.dropna().abs().max()<=1
 A=pd.DataFrame(index=a.index);B=A.copy()
 for p,k in [("ewma","ewma"),("blend","blend_close"),("atm","atm_close"),("settle","blend_settle"),("close60","close60")]:
  x=fa[k].fillna(fa.ewma);y=fb[k].fillna(fb.ewma)
  A[p]=x/y;B[p]=np.sqrt((x*x+y*y+2*corr*x*y).clip(lower=0)/4)
 B["direct_ewma"]=np.sqrt(ew(l.pow(2))*244);B["direct_close60"]=l.rolling(60,min_periods=60).std()*np.sqrt(244)
 ta=la.rolling(20,min_periods=20).std().shift(-20)*np.sqrt(244);tb=lb.rolling(20,min_periods=20).std().shift(-20)*np.sqrt(244)
 T=pd.DataFrame(dict(relative=ta/tb,portfolio=l.rolling(20,min_periods=20).std().shift(-20)*np.sqrt(244)),index=a.index)
 common=fa.atm_close.notna()&fb.atm_close.notna()&fa.ewma.notna()&fb.ewma.notna()
 return A,B,T,common
def eval_(a,target,common,pair,kind):
 Z=a.assign(target=target);good=Z.notna().all(axis=1)&(Z>0).all(axis=1)
 start=int(np.flatnonzero(good&common)[0]);R=[];D=[]
 ref="ewma" if kind=="relative" else "direct_ewma"
 for sample in ("common","fallback"):
  valid=good&common if sample=="common" else good
  for off in range(20):
   ix=np.arange(start+off,len(a),20);g=Z.iloc[ix].loc[valid.iloc[ix]]
   for win,d in [("all",g),("early",g[g.index<"2024-01-01"]),("late",g[g.index>="2024-01-01"])]:
    if len(d)<5:continue
    base=(np.log(d[ref])-np.log(d.target))**2
    for p in a.columns:
     loss=(np.log(d[p])-np.log(d.target))**2;v=(base-loss).to_numpy();n=len(v)
     rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n]
     correct=float(((d[p]>1)==(d.target>1)).mean()) if kind=="relative" else np.nan
     R.append(dict(pair=pair,kind=kind,sample=sample,offset=off,window=win,policy=p,n=n,msle=loss.mean(),gain=v.mean(),ci_lo=np.quantile(v[ix].mean(1),.025),trim3=np.sort(v)[:-3].mean(),rank_accuracy=correct))
     D.extend(dict(pair=pair,kind=kind,sample=sample,offset=off,window=win,policy=p,date=dt,forecast=x[p],realized=x.target) for dt,x in d.iterrows())
 return R,D
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);q=p.parse_args();r=q.root;o=q.out
 base=module(r/"dot_v2_option_implied_risk_forecast_20270102"/"strategy.py")
 f,d,h1,h2=base.read(r);F={p:base.feat(a,f,p) for p,a in d.items()};R=[];D=[]
 for pa,pb in combinations(("IO","HO","MO"),2):
  a,b=d[pa],d[pb];A,B,T,c=gen(a,b,F[pa],F[pb]);cut=1000
  a2=a.copy();a2.iloc[cut:]*=2;b2=b.copy();b2.iloc[cut:]*=.5
  fa=F[pa].copy();fa.iloc[cut:]*=3;fb=F[pb].copy();fb.iloc[cut:]*=.7
  A2,B2,_,c2=gen(a2,b2,fa,fb);pd.testing.assert_frame_equal(A.iloc[:cut],A2.iloc[:cut]);pd.testing.assert_frame_equal(B.iloc[:cut],B2.iloc[:cut])
  for kind,X in [("relative",A),("portfolio",B)]:
   rr,dd=eval_(X,T[kind],c,pa+"_"+pb,kind);R+=rr;D+=dd
 T=pd.DataFrame(R);D=pd.DataFrame(D);T.to_csv(o/"phase_results.csv",index=False);D.to_csv(o/"decisions.csv",index=False)
 S=T.groupby(["pair","kind","sample","window","policy"]).agg(n=("n","sum"),phases=("n","size"),median_msle=("msle","median"),median_gain=("gain","median"),positive=("gain",lambda x:(x>0).sum()),ci_positive=("ci_lo",lambda x:(x>0).sum()),trim_positive=("trim3",lambda x:(x>0).sum()),rank_accuracy=("rank_accuracy","median")).reset_index();S.to_csv(o/"summary.csv",index=False)
 proof=dict(days=len(f),pairs=3,phase_results=len(T),comparisons=len(D),feature_sha=h1,index_sha=h2,prefix=True,forecast_not_trade=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.sample=="fallback")&(S.window=="all")].round(5).to_string(index=False))
if __name__=="__main__":main()
