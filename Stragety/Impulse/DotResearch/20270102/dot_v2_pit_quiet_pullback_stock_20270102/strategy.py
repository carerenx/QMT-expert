"""Study373: full-market point-in-time strong-stock quiet pullback.
Fixed date calendar, daily-open/round-lot proxy only; no actual 5m fills.
Freeze all targets before any forward evaluation.
"""
from pathlib import Path
import argparse,hashlib,json,importlib.util,math
import numpy as np,pandas as pd
def modu(path):
 s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def select(j,board,close,ref,trade,amount,st):
    # Signal is evaluated at date j's close, only data <= j.
    C=close[j-59:j+1];R=ref[j-59:j+1];T=trade[j-59:j+1]
    with np.errstate(invalid="ignore",divide="ignore"):
     valid=np.isfinite(C)&np.isfinite(R)&(C>0)&(R>0)&((T==1)|((T==0)&(abs(C/R-1)<1e-7)))
     rr=np.log(C.astype(float)/R.astype(float))
    a=amount[j-20:j];finite=np.isfinite(a).all(0);med=np.full(len(board),np.nan);med[finite]=np.median(a[:,finite],axis=0)
    ok=board&valid.all(0)&(trade[j]==1)&(st[j]==0)&finite&(med>=1e8)&(close[j]>3)&(close[j]<90)&np.isfinite(amount[j])
    score=rr[:55].sum(0);pull=rr[55:].sum(0)
    if ok.sum()<50:return {},{},{}
    threshold=np.quantile(score[ok],.8);strong=ok&(score>=threshold)
    low=strong&(pull<0)&(amount[j]<=.8*med)
    back=strong&(pull<0)
    def pick(mask):return sorted(np.flatnonzero(mask),key=lambda x:(-score[x],int(x)))[:5]
    return {"quiet_pullback":pick(low),"any_pullback":pick(back),"strength":pick(strong)},score,med
def simulate_target(j,idx,capital,pressure,close,ref,op,trade):
    """Only screening: adjusted gross-return proxy with initial round-lot
    notional and explicit conservative costs, not actual fills or action ledger."""
    fee_rate=.004 if pressure else .002 # per side proxy inclusive market costs
    budget=capital/5;account=capital;unknown=False;seats=0;details=[]
    entry=j+1;due=entry+5
    for k in idx:
      if trade[entry,k]!=1 or not np.isfinite(op[entry,k]) or not np.isfinite(ref[entry,k]) or ref[entry,k]<=0 or not 3<op[entry,k]<90 or op[entry,k]>=ref[entry,k]*1.095:
        details.append(dict(idx=k,filled=False,reason="entry_unavailable",ret=0.,qty=0,exit_index=-1));continue
      p=float(op[entry,k]);n=int(budget/(p*100))*100
      while n>0 and n*p*(1+fee_rate)+5>budget:n-=100
      if not n:details.append(dict(idx=k,filled=False,reason="min_lot",ret=0.,qty=0,exit_index=-1));continue
      seats+=1;exit=-1
      for h in range(due,min(due+5,len(close))):
        if trade[h,k]==1 and np.isfinite(op[h,k]) and np.isfinite(ref[h,k]) and ref[h,k]>0 and op[h,k]>ref[h,k]*.905:exit=h;break
      if exit<0:
        unknown=True;details.append(dict(idx=k,filled=True,reason="exit_unavailable",ret=np.nan,qty=n,exit_index=-1));continue
      q=close[entry+1:exit,k];refh=ref[entry+1:exit,k];t=trade[entry+1:exit,k]
      known=np.isfinite(q)&np.isfinite(refh)&(q>0)&(refh>0)&((t==1)|((t==0)&(abs(q/refh-1)<1e-7)))
      if not known.all() or not np.isfinite(close[entry,k]) or close[entry,k]<=0:
        unknown=True;details.append(dict(idx=k,filled=True,reason="missing_hold_reference",ret=np.nan,qty=n,exit_index=exit));continue
      total=np.log(float(close[entry,k])/p)+np.log(q.astype(float)/refh.astype(float)).sum()+np.log(float(op[exit,k])/float(ref[exit,k]))
      gross=n*p;ending=gross*np.exp(total);cost=gross*fee_rate+5+ending*fee_rate+5;profit=ending-gross-cost;account+=profit
      details.append(dict(idx=k,filled=True,reason="ok",ret=profit/capital,qty=n,exit_index=exit))
    return (account/capital-1 if not unknown else np.nan),seats,unknown,details
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 A=np.load(a.root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz")
 D=A["dates"].tolist();C=A["codes"].tolist();board=np.array([c.startswith(("sh.60","sz.00")) for c in C])
 close=A["close"];ref=A["preclose"];trade=A["trade"];amount=A["amount"];st=A["st"];op=A["open"]
 F=pd.read_csv(a.root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv")
 b=F[F.excluded_group==-1].set_index("date").reindex(D)
 m=modu(a.loader);_,adj,_,_,_,_=m.load(a.root);assert adj.index.tolist()==D
 trend=adj["510300"].pct_change(20)
 freeze=[];targetrows=[]
 for offset in (0,5):
  for j in range(60+offset,len(D)-11,10):
    policies,score,med=select(j,board,close,ref,trade,amount,st)
    if not policies:continue
    market="broad_up" if b.b20.iloc[j]>=.60 and trend.iloc[j]>0 else "other"
    for policy,ix in policies.items():
        freeze.append(dict(date=D[j],j=j,offset=offset,state=market,policy=policy,picks=" ".join(C[k] for k in ix),count=len(ix)))
        for r,k in enumerate(ix):targetrows.append(dict(date=D[j],offset=offset,state=market,policy=policy,rank=r+1,code=C[k],score=score[k],prior20_amount=med[k]))
 T=pd.DataFrame(freeze);T.to_csv(a.out/"frozen_targets.csv",index=False);pd.DataFrame(targetrows).to_csv(a.out/"target_details.csv",index=False)
 sha=hashlib.sha256((a.out/"frozen_targets.csv").read_bytes()).hexdigest();(a.out/"freeze.json").write_text(json.dumps(dict(sha256=sha,targets=len(T),unique_dates=T.date.nunique())))
 # Check selection unchanged when only future day observations are mutated.
 j=300;before=select(j,board,close,ref,trade,amount,st)[0];after=select(j,board,close[:j+1],ref[:j+1],trade[:j+1],amount[:j+1],st[:j+1])[0];assert before==after
 ci={c:i for i,c in enumerate(C)};rows=[];details=[]
 for x in T.itertuples():
    ix=[ci[c] for c in x.picks.split()]
    for cap in (20000,30000,50000):
     for press in (False,True):
      net,seats,unknown,rr=simulate_target(x.j,ix,cap,press,close,ref,op,trade)
      key=dict(date=x.date,offset=x.offset,state=x.state,policy=x.policy,capital=cap,pressure=press)
      rows.append(dict(**key,ret=net,seats=seats,unknown=unknown))
      for z in rr:details.append(dict(**key,code=C[z["idx"]],reason=z["reason"],filled=z["filled"],qty=z["qty"],ret=z["ret"],exit_date=D[z["exit_index"]] if z["exit_index"]>=0 else ""))
 assert hashlib.sha256((a.out/"frozen_targets.csv").read_bytes()).hexdigest()==sha
 P=pd.DataFrame(rows);P.to_csv(a.out/"paths.csv",index=False);pd.DataFrame(details).to_csv(a.out/"proxy_fills.csv",index=False)
 Q=P.pivot(index=["date","offset","state","capital","pressure"],columns="policy",values="ret").reset_index()
 out=[]
 # Same-date matched coverage only; disclose all missing before comparing.
 for (cap,press,off),g in Q.groupby(["capital","pressure","offset"]):
  for state in ("all","broad_up","other"):
   v=g if state=="all" else g[g.state==state]
   for pe,w in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("late2026",v[v.date>="2026-08-07"])]:
    for ctrl in ("any_pullback","strength"):
     z=w[["quiet_pullback",ctrl]].dropna()
     if not len(z):continue
     d=(z.quiet_pullback-z[ctrl]).to_numpy();n=len(d);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/6))))[:,:,None]+np.arange(6))%n).reshape(5000,-1)[:,:n];bs=d[ix].mean(1)
     out.append(dict(capital=cap,pressure=press,offset=off,state=state,period=pe,control=ctrl,dates=len(w),complete=n,quiet=z.quiet_pullback.mean(),control_mean=z[ctrl].mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 S=pd.DataFrame(out);S.to_csv(a.out/"summary.csv",index=False)
 print(S[(S.capital==50000)&S.pressure&(S.state=="broad_up")&(S.period.isin(["all","2024+","late2026"]))].round(4).to_string(index=False))
 print("frozen groups",len(T),"unique dates",T.date.nunique(),"proxy paths",len(P),"unsettled",int(P.unknown.sum()),"freeze",sha,flush=True)
if __name__=="__main__":main()

