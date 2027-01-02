"""Freeze the full causal rankings for actual-minute resilience test.
No future quote reads and no selection by subsequent performance."""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def rank_all(j,codes,market,close,ref,trade,amount,st,members):
 q=close[j-60:j];r=ref[j-60:j];t=trade[j-60:j];a=amount[j-20:j]
 with np.errstate(invalid="ignore",divide="ignore"):
    valid=np.isfinite(q)&np.isfinite(r)&(q>0)&(r>0)&((t==1)|((t==0)&(abs(q/r-1)<1e-7)))
    lr=np.log(q.astype(float)/r.astype(float))
 x=market[j-60:j];assert len(x)==60 and np.isfinite(x).all()
 x0=x[:50]-x[:50].mean();den=float(x0@x0);assert den>0
 beta=np.sum((lr[:50]-np.mean(lr[:50],axis=0))*x0[:,None],axis=0)/den
 residual=lr[50:].sum(0)-beta*x[50:].sum();vol=np.std(lr[-20:],axis=0,ddof=1)
 board=np.array([c.startswith(("sh.60","sz.00")) for c in codes])
 med=np.full(len(codes),np.nan);finite=np.isfinite(a).all(0);med[finite]=np.median(a[:,finite],axis=0)
 ok=valid.all(0)&members&board&finite&(med>=1e8)&(st[j]==0)&np.isfinite(ref[j])&(ref[j]>0)&np.isfinite(beta)&np.isfinite(residual)&(close[j-1]>3)&(close[j-1]<90)
 ix=np.flatnonzero(ok);assert len(ix)>=20
 return {"resilience":sorted(ix,key=lambda k:(-residual[k],codes[k])),"high_vol":sorted(ix,key=lambda k:(-vol[k],codes[k]))},residual,beta,vol
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 r=a.root;prior=r/"dot_v2_pit_residual_dip_screen_20270102";F=pd.read_csv(prior/"frozen_targets.csv");F=F[(F.group==F.state_pool)&F.policy.isin(["resilience","high_vol"])];assert len(F)==50
 m=mod(a.loader,"verified");cl,adj,bars,act,quality,audit=m.load(r)
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");M=np.load(r/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();assert D==cl.index.tolist() and M["dates"].tolist()==D and M["codes"].tolist()==C
 close=A["close"];ref=A["preclose"];trade=A["trade"];amount=A["amount"];st=A["st"];mem=M["membership"]
 market=np.log(adj["510300"]).diff().to_numpy();rows=[]
 for (date,group),g in F.groupby(["date","group"]):
    j=int(g.j.iloc[0]);k=1 if group=="hs300" else 2;arms,res,beta,vol=rank_all(j,C,market,close,ref,trade,amount,st,mem[j-1,:,k])
    for po,idx in arms.items():
        old=g[g.policy==po].iloc[0];assert " ".join(C[k] for k in idx[:5])==old.picks
        for n,k in enumerate(idx):
            rows.append(dict(date=date,j=j,group=group,policy=po,rank=n+1,symbol=C[k],code=C[k][3:],ref=float(ref[j,k]),residual=res[k],beta=beta[k],vol=vol[k],known_old=bool(old.known_old)))
 P=pd.DataFrame(rows);f=a.out/"rank_freeze.csv"
 content=P.to_csv(index=False).encode()
 if f.exists():assert f.read_bytes()==content
 else:f.write_bytes(content)
 result=dict(groups=len(F),dates=F.date.nunique(),ranks=len(P),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),top5_exact=50,prior_screen_sha=hashlib.sha256((prior/"frozen_targets.csv").read_bytes()).hexdigest())
 (a.out/"rank_freeze.json").write_text(json.dumps(result,indent=2));print(result)
if __name__=="__main__":main()

