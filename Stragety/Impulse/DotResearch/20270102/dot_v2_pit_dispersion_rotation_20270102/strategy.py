"""Point-in-time market-dispersion cross-sectional rotation, monthly-scale.
Daily opening-price proxy only; no actual 5m fill, no broker.
"""
import argparse,importlib.util,hashlib,json
from pathlib import Path
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("previous",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def industry_snapshots(root,codes,dates):
    p=root/"dot_dynamic_industry_index_20270102";m=json.loads((p/"source_manifest.json").read_text());ci={c:i for i,c in enumerate(codes)};out={}
    for d in m["dates"]:
        q=pd.read_csv(p/"raw"/f"industry_{d}.csv",dtype=str).fillna("")
        v=np.full(len(codes),"",dtype="<U4");ind=q.industry.str.extract(r"^([A-Z][0-9]{2})",expand=False)
        for c,k in zip(q.code,ind):
            if c in ci and pd.notna(k):v[ci[c]]=k
        out[d]=v
    return out
def pick(j,board,close,ref,trade,amount,st,ind):
    c=close[j-19:j+1];r=ref[j-19:j+1];t=trade[j-19:j+1]
    with np.errstate(invalid="ignore",divide="ignore"):
     valid=np.isfinite(c)&np.isfinite(r)&(c>0)&(r>0)&((t==1)|((t==0)&(abs(c/r-1)<1e-7)))
     score=np.log(c.astype(float)/r.astype(float)).sum(0)
    a=amount[j-20:j];finite=np.isfinite(a).all(0);med=np.full(len(board),np.nan);med[finite]=np.median(a[:,finite],axis=0)
    ok=board&valid.all(0)&(trade[j]==1)&(st[j]==0)&finite&(med>=1e8)&(close[j]>3)&(close[j]<90)&(ind!="")
    ix=np.flatnonzero(ok)
    if len(ix)<50:return None
    groups={}
    for h in np.unique(ind[ix]):
       z=ix[ind[ix]==h]
       if len(z)>=5:groups[h]=z
    winners=[sorted(z,key=lambda k:(-score[k],int(k)))[0] for z in groups.values()]
    losers=[sorted(z,key=lambda k:(score[k],int(k)))[0] for z in groups.values()]
    w=sorted(winners,key=lambda k:(-score[k],int(k)))[:5]
    l=sorted(losers,key=lambda k:(score[k],int(k)))[:5]
    if len(w)<5 or len(l)<5:return None
    return w,l,score
def simulate(j,idx,capital,pressure,close,ref,op,trade):
    rate=.004 if pressure else .002;budget=capital/5;nav=capital;unknown=False;seats=0;detail=[]
    entry=j+1;target=entry+20
    for k in idx:
      if trade[entry,k]!=1 or not np.isfinite(op[entry,k]) or not np.isfinite(ref[entry,k]) or ref[entry,k]<=0 or not 3<op[entry,k]<90 or op[entry,k]>=ref[entry,k]*1.095:
        detail.append(dict(idx=k,status="unavailable_entry",qty=0,ret=0.));continue
      p=float(op[entry,k]);n=int(budget/(p*100))*100
      while n>0 and n*p*(1+rate)+5>budget:n-=100
      if not n:detail.append(dict(idx=k,status="min_lot",qty=0,ret=0.));continue
      seats+=1;exit=-1
      for h in range(target,min(target+5,len(close))):
        if trade[h,k]==1 and np.isfinite(op[h,k]) and np.isfinite(ref[h,k]) and ref[h,k]>0 and op[h,k]>ref[h,k]*.905:exit=h;break
      if exit<0:unknown=True;detail.append(dict(idx=k,status="unavailable_exit",qty=n,ret=np.nan));continue
      q=close[entry+1:exit,k];rr=ref[entry+1:exit,k];t=trade[entry+1:exit,k]
      known=np.isfinite(q)&np.isfinite(rr)&(q>0)&(rr>0)&((t==1)|((t==0)&(abs(q/rr-1)<1e-7)))
      if not known.all() or not np.isfinite(close[entry,k]) or close[entry,k]<=0:unknown=True;detail.append(dict(idx=k,status="missing_reference",qty=n,ret=np.nan));continue
      gross=n*p;end=gross*np.exp(np.log(float(close[entry,k])/p)+np.log(q.astype(float)/rr.astype(float)).sum()+np.log(float(op[exit,k])/float(ref[exit,k])))
      profit=end-gross-gross*rate-end*rate-10;nav+=profit
      detail.append(dict(idx=k,status="priced",qty=n,ret=profit/capital))
    return (nav/capital-1 if not unknown else np.nan),seats,unknown,detail
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 A=np.load(a.root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();board=np.array([c.startswith(("sh.60","sz.00")) for c in C])
 close=A["close"];ref=A["preclose"];op=A["open"];trade=A["trade"];amount=A["amount"];st=A["st"]
 snapshots=industry_snapshots(a.root,C,D);snapdates=sorted(snapshots)
 F=pd.read_csv(a.root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");b=F[F.excluded_group==-1].set_index("date").reindex(D)
 # Compare current 5-day median dispersion to 60-session median prior to it.
 disp5=b.dispersion.rolling(5).median();refdisp=b.dispersion.rolling(60).median().shift(5)
 high=disp5>refdisp
 targets=[];detail=[]
 for offset in (0,13):
  for j in range(65+offset,len(D)-26,26):
    prior=[d for d in snapdates if d<D[j]]
    if not prior or not np.isfinite(b.b20.iloc[j]):continue
    snap=prior[-1];result=pick(j,board,close,ref,trade,amount,st,snapshots[snap])
    if result is None:continue
    w,l,score=result;state="high_up" if high.iloc[j] and b.b20.iloc[j]>=.5 else "high_down" if high.iloc[j] else "low"
    for arm,ix in [("momentum",w),("reversal",l),("state_strategy",w if state=="high_up" else l if state=="high_down" else [])]:
      targets.append(dict(date=D[j],j=j,offset=offset,state=state,industry_snapshot=snap,policy=arm,picks=" ".join(C[k] for k in ix)))
      detail.extend(dict(date=D[j],offset=offset,policy=arm,code=C[k],industry=snapshots[snap][k],score=score[k]) for k in ix)
 j=300; snap=max(x for x in snapdates if x<D[j]); a0=pick(j,board,close,ref,trade,amount,st,snapshots[snap]); a1=pick(j,board,close[:j+1],ref[:j+1],trade[:j+1],amount[:j+1],st[:j+1],snapshots[snap]); assert a0[:2]==a1[:2]; print("PREFIX_TEST passed",flush=True)
 T=pd.DataFrame(targets);T.to_csv(a.out/"frozen_targets.csv",index=False);pd.DataFrame(detail).to_csv(a.out/"target_details.csv",index=False)
 sha=hashlib.sha256((a.out/"frozen_targets.csv").read_bytes()).hexdigest();(a.out/"freeze.json").write_text(json.dumps(dict(sha256=sha,groups=len(T),dates=T.date.nunique())))
 ci={c:i for i,c in enumerate(C)};paths=[];legs=[]
 for x in T.itertuples():
  ix=[ci[c] for c in x.picks.split()]
  for cap in (20000,30000,50000):
   for pressure in (False,True):
    r,n,unknown,rr=simulate(x.j,ix,cap,pressure,close,ref,op,trade);key=dict(date=x.date,offset=x.offset,state=x.state,policy=x.policy,capital=cap,pressure=pressure)
    paths.append(dict(**key,ret=r,seats=n,unknown=unknown))
    for z in rr:legs.append(dict(**key,code=C[z["idx"]],status=z["status"],qty=z["qty"],ret=z["ret"]))
 P=pd.DataFrame(paths);P.to_csv(a.out/"paths.csv",index=False);pd.DataFrame(legs).to_csv(a.out/"legs.csv",index=False)
 Q=P.pivot(index=["date","offset","state","capital","pressure"],columns="policy",values="ret").reset_index();out=[]
 for (cap,pr,off),g in Q.groupby(["capital","pressure","offset"]):
  for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
   for ctrl in ("momentum","reversal"):
    z=v.dropna(subset=["state_strategy",ctrl])
    if not len(z):continue
    x=(z.state_strategy-z[ctrl]).to_numpy();n=len(x);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=x[ix].mean(1)
    out.append(dict(capital=cap,pressure=pr,offset=off,period=pe,control=ctrl,dates=len(v),complete=n,state_mean=z.state_strategy.mean(),control_mean=z[ctrl].mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 S=pd.DataFrame(out);S.to_csv(a.out/"summary.csv",index=False);print(S[(S.capital==50000)&S.pressure].round(4).to_string(index=False))
 print("frozen groups",len(T),"dates",T.date.nunique(),"paths",len(P),"unsettled",int(P.unknown.sum()),"freeze",sha)
if __name__=="__main__":main()


