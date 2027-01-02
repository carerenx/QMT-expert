"""Study382: point-in-time beta-residual stock-pulse dip architecture.
Independent fixed event calendar; initial daily-opening proxy screen only.
No actual stock 5m fill claim or broker use.
"""
from pathlib import Path
from decimal import Decimal
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def event_calendar(close,adj,bar,actions,quality):
    dates=close.index.tolist();c=close["510300"].to_numpy();a=adj["510300"].to_numpy()
    raw=bar["510300"];act=actions["510300"];q=quality["510300"]
    rows=[];lock=-1
    for j in range(60,len(dates)-18):
        if j<=lock or not q[j] or raw[j,5,4]<=0:continue
        cash,split,_=act.get(dates[j],(0.,1.,""))
        ref=(c[j-1]-cash)/split
        # Today's factor derived from previous close and known ex-date action
        # only; no today's final close or future bars.
        quote=a[j-1]*raw[j,5,3]/ref
        if Decimal(str(quote))*25<Decimal(str(a[j-10]))*24:
            mode="dip";hold=12
        elif Decimal(str(quote))*40>Decimal(str(a[j-3]))*41:
            mode="jump";hold=3
        else:continue
        rows.append(dict(date=dates[j],mode=mode,j=j,hold=hold,signal10=quote))
        lock=j+hold+5
    return pd.DataFrame(rows)
def ranks(j,codes,market,close,ref,trade,amount,st,members):
    q=close[j-60:j];r=ref[j-60:j];t=trade[j-60:j];a=amount[j-20:j]
    with np.errstate(invalid="ignore",divide="ignore"):
        valid=np.isfinite(q)&np.isfinite(r)&(q>0)&(r>0)&((t==1)|((t==0)&(abs(q/r-1)<1e-7)))
        lr=np.log(q.astype(float)/r.astype(float))
    x=market[j-60:j];assert len(x)==60 and np.isfinite(x).all()
    # Beta fit on first 50 sessions; residual scores use separate last 10.
    x0=x[:50]-x[:50].mean();den=float(x0@x0);assert den>0
    beta=np.sum((lr[:50]-np.mean(lr[:50],axis=0))*x0[:,None],axis=0)/den
    residual=lr[50:].sum(0)-beta*x[50:].sum()
    vol=np.std(lr[-20:],axis=0,ddof=1)
    board=np.array([c.startswith(("sh.60","sz.00")) for c in codes])
    med=np.full(len(codes),np.nan);f=np.isfinite(a).all(0);med[f]=np.median(a[:,f],axis=0)
    ok=valid.all(0)&members&board&f&(med>=1e8)&(st[j]==0)&np.isfinite(ref[j])&(ref[j]>0)&np.isfinite(beta)&np.isfinite(residual)&(close[j-1]>3)&(close[j-1]<90)
    ix=np.flatnonzero(ok)
    if len(ix)<20:return None
    pick=lambda z,sign: sorted(ix,key=lambda k:(sign*z[k],codes[k]))[:5]
    return {"resilience":pick(residual,-1),"idiosyncratic_pressure":pick(residual,1),"high_vol":pick(vol,-1)},residual,beta,vol,len(ix)
def sim(j,picks,cap,pressure,close,ref,op,trade):
    # Next session daily-open proxy, 12-day hold, no t+3 refill.
    # Corporate return approximated by raw/reference growth, not exact ledger.
    rate=.004 if pressure else .002;bu=cap/5;nav=cap;seats=0;unknown=False;legs=[]
    en=j+1;due=en+12
    for k in picks:
        p=float(op[en,k])
        if trade[en,k]!=1 or not np.isfinite(p) or not np.isfinite(ref[en,k]) or ref[en,k]<=0 or not 3<p<90 or p>=ref[en,k]*1.095:
            legs.append(dict(idx=k,status="entry",qty=0,ret=0.));continue
        n=int(bu/(p*100))*100
        while n>0 and n*p*(1+rate)+5>bu:n-=100
        if not n:legs.append(dict(idx=k,status="lot",qty=0,ret=0.));continue
        seats+=1;exit=-1
        for h in range(due,min(due+5,len(close))):
            if trade[h,k]==1 and np.isfinite(op[h,k]) and np.isfinite(ref[h,k]) and ref[h,k]>0 and op[h,k]>ref[h,k]*.905:exit=h;break
        if exit<0:unknown=True;legs.append(dict(idx=k,status="no_exit",qty=n,ret=np.nan));continue
        x=close[en+1:exit,k];rr=ref[en+1:exit,k];t=trade[en+1:exit,k]
        good=np.isfinite(x)&np.isfinite(rr)&(x>0)&(rr>0)&((t==1)|((t==0)&(abs(x/rr-1)<1e-7)))
        if not good.all() or not np.isfinite(close[en,k]) or close[en,k]<=0:
            unknown=True;legs.append(dict(idx=k,status="no_reference",qty=n,ret=np.nan));continue
        ratio=np.exp(np.log(float(close[en,k])/p)+np.log(x.astype(float)/rr.astype(float)).sum()+np.log(float(op[exit,k])/float(ref[exit,k])))
        gross=n*p;end=gross*ratio;profit=end-gross-rate*(gross+end)-10;nav+=profit
        legs.append(dict(idx=k,status="priced",qty=n,ret=profit/cap))
    return (nav/cap-1 if not unknown else np.nan),seats,unknown,legs
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 m=mod(a.loader,"verified");cl,adj,bars,actions,quality,audit=m.load(a.root)
 E=event_calendar(cl,adj,bars,actions,quality);E.to_csv(a.out/"event_calendar.csv",index=False)
 # Verify calendar prefix by changing only future same-day stock-independent ETF
 # final close/adjusted close; earlier events must not change.
 t=700;cl2=cl.copy();adj2=adj.copy();cl2.iloc[t:]*=1.1;adj2.iloc[t:]*=1.1
 pd.testing.assert_frame_equal(E[E.j<t].reset_index(drop=True),event_calendar(cl2,adj2,bars,actions,quality).query("j<@t").reset_index(drop=True))
 A=np.load(a.root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");M=np.load(a.root/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist()
 assert D==cl.index.tolist() and M["dates"].tolist()==D and M["codes"].tolist()==C
 close=A["close"];ref=A["preclose"];op=A["open"];trade=A["trade"];amount=A["amount"];st=A["st"];mem=M["membership"];req=M["request"]
 market=np.log(adj["510300"]).diff().to_numpy()
 B=pd.read_csv(a.root/"dot_actual_index_constituent_audit_20270102"/"breadth.csv")
 b5=B[B.h==5].pivot(index="date",columns="index",values="breadth")
 old=pd.read_csv(a.root/"dot_historical_constituent_target_freeze_20270102"/"events.csv");known=set(old.date)
 targets=[];detail=[];skipped=[]
 for e in E[E["mode"]=="dip"].itertuples():
     j=e.j;prior=D[j-1]
     if prior not in b5.index or not np.isfinite(b5.loc[prior,["hs300","zz500"]].to_numpy(float)).all() or req[j-1,2]=="2021-09-30":
        skipped.append(dict(date=e.date,reason="membership_or_breadth"));continue
     state_pool="hs300" if b5.loc[prior,"hs300"]<=b5.loc[prior,"zz500"] else "zz500"
     for group,k in (("hs300",1),("zz500",2)):
        rr=ranks(j,C,market,close,ref,trade,amount,st,mem[j-1,:,k])
        if rr is None:skipped.append(dict(date=e.date,reason="insufficient_"+group));continue
        arms,res,beta,v,n=rr
        for po,ix in arms.items():
            targets.append(dict(date=e.date,j=j,group=group,state_pool=state_pool,policy=po,known_old=e.date in known,picks=" ".join(C[k0] for k0 in ix),eligible=n))
            detail.extend(dict(date=e.date,group=group,policy=po,rank=l+1,code=C[k0],residual=res[k0],beta=beta[k0],vol=v[k0]) for l,k0 in enumerate(ix))
 T=pd.DataFrame(targets);T.to_csv(a.out/"frozen_targets.csv",index=False);pd.DataFrame(detail).to_csv(a.out/"scores.csv",index=False);pd.DataFrame(skipped).to_csv(a.out/"skipped.csv",index=False)
 sha=hashlib.sha256((a.out/"frozen_targets.csv").read_bytes()).hexdigest();(a.out/"freeze.json").write_text(json.dumps(dict(hash=sha,dates=T.date.nunique(),groups=len(T),calendar_events=len(E),dip_calendar=int(E["mode"].eq("dip").sum()),known_overlap=T[T.known_old].date.nunique())))
 ci={c:k for k,c in enumerate(C)};paths=[];legs=[]
 for x in T.itertuples():
    picks=[ci[c] for c in x.picks.split()]
    for cap in (20000,30000,50000):
      for pressure in (False,True):
        r,n,unknown,rr=sim(x.j,picks,cap,pressure,close,ref,op,trade)
        key=dict(date=x.date,group=x.group,state_pool=x.state_pool,policy=x.policy,known_old=x.known_old,capital=cap,pressure=pressure)
        paths.append(dict(**key,ret=r,seats=n,unknown=unknown));legs.extend(dict(**key,code=C[z["idx"]],status=z["status"],qty=z["qty"],ret=z["ret"]) for z in rr)
 P=pd.DataFrame(paths);P.to_csv(a.out/"paths.csv",index=False);pd.DataFrame(legs).to_csv(a.out/"legs.csv",index=False)
 X=P.pivot(index=["date","group","state_pool","known_old","capital","pressure"],columns="policy",values="ret").reset_index()
 R=[]
 for (cap,pressure),g in X.groupby(["capital","pressure"]):
  for scope,v in [("both",g),("state",g[g.group==g.state_pool])]:
   for pe,w in [("all",v),("novel_calendar",v[~v.known_old]),("2024+",v[v.date>="2024-01-01"]),("late2026",v[v.date>="2026-08-07"])]:
    for po in ("resilience","idiosyncratic_pressure"):
     q=w.dropna(subset=[po,"high_vol"])
     if not len(q):continue
     z=q.groupby("date")[[po,"high_vol"]].mean();delta=(z[po]-z.high_vol).to_numpy();n=len(delta);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=delta[ix].mean(1)
     R.append(dict(capital=cap,pressure=pressure,scope=scope,period=pe,policy=po,groups=len(q),dates=n,mean=z[po].mean(),control=z.high_vol.mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 S=pd.DataFrame(R);S.to_csv(a.out/"summary.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period.isin(["all","novel_calendar","2024+"]))].round(4).to_string(index=False))
 print("calendar",len(E),"dip",int(E["mode"].eq("dip").sum()),"frozen dates",T.date.nunique(),"old overlap",T[T.known_old].date.nunique(),"paths",len(P),"unknown",int(P.unknown.sum()))
if __name__=="__main__":main()


