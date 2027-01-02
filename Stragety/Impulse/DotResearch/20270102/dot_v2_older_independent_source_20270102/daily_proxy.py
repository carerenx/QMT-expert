"""Study363: independent earlier historical daily-open *proxy* validation.
Not an actual 5-minute replay; no claim of executable fills."""
from pathlib import Path
import argparse, importlib.util, math, json
import numpy as np,pandas as pd
CODES=("510050","510300","510500","510210","159915")
def module(path):
 s=importlib.util.spec_from_file_location("shock",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def prepare(root,source):
 ap=pd.read_csv(root/"dot_etf_expansion_20270102/actions_parsed.csv",dtype={"code":str})
 original=pd.read_csv(root/"dot_etf_expansion_20270102/daily_raw.csv",dtype={"code":str})
 data={};adj={};actions={};audit=[]
 for c in CODES:
  tx=pd.read_csv(source/(c+"_daily.csv")).set_index("date")
  sym=("sz." if c.startswith("15") else "sh.")+c
  bs=pd.read_csv(source/(sym+"_d_2015-01-01.csv")).set_index("date")
  trad=bs[bs.volume>0];join=tx.join(trad,lsuffix="_tx",rsuffix="_bs",how="inner")
  assert len(join)==len(tx)==len(trad),(c,len(join),len(tx),len(trad))
  errs={x:float(abs(join[x+"_tx"]-join[x+"_bs"]).max()) for x in ("open","high","low","close")}
  matches={x:float((abs(join[x+"_tx"]-join[x+"_bs"])<=.0011).mean()) for x in ("open","high","low","close")}
  old=original[original.code==c].set_index("date")
  overlap=old.join(bs,lsuffix="_old",rsuffix="_bs",how="inner")
  cmp=float((abs(overlap.close_old-overlap.close_bs)<=.0011).mean())
  assert min(matches.values())>=.995 and cmp>=.995,(c,matches,cmp)
  ac={}
  for a in ap[(ap.code==c)&(ap.date>="2015-01-01")&(ap.date<="2020-06-30")].itertuples():
   dt=str(a.date)
   if a.split!=1:
    # The official conversion 2015-04-14 occurred while trading was suspended.
    # Use first actual quoted session for price reference and quantity shift.
    assert c=="510500" and dt=="2015-04-14"
    dt=trad.index[trad.index>=dt][0];assert dt=="2015-04-15"
    i=bs.index.get_loc(dt);assert abs(bs.open.iloc[i]/bs.close.iloc[i-1]*a.split-1)<.03
   assert dt in bs.index
   ac[dt]=(float(a.cash),float(a.split),str(a.payment))
  price=bs.close.to_numpy();cash=np.array([ac.get(dt,(0,1,""))[0] for dt in bs.index]);split=np.array([ac.get(dt,(0,1,""))[1] for dt in bs.index])
  ref=(np.r_[price[0],price[:-1]]-cash)/split;assert (ref>0).all()
  corrected=np.cumprod(price/ref)
  assert np.max(abs(np.log(corrected[1:]/corrected[:-1])))<.25
  data[c]=bs;adj[c]=pd.Series(corrected,index=bs.index);actions[c]=ac
  audit.append(dict(code=c,bs_days=len(bs),tx_days=len(tx),zero_volume_days=int((bs.volume==0).sum()),overlap=len(join),minute_overlap=len(overlap),minute_close_match=cmp,actions=len(ac),**{f"{x}_max_error":y for x,y in errs.items()},**{f"{x}_match":y for x,y in matches.items()}))
 A=pd.DataFrame(adj);assert not A.isna().any().any()
 return data,A,actions,pd.DataFrame(audit)

def sim(data,sig,actions,code,capital,impact):
    # Opening print is a proxy, not witnessed capacity/5m execution.
    # No fill on source-verified zero volume/suspension; retry on next date.
    p=data[code];ac=actions[code];cash=float(capital);qty=0;due={};rows=[];orders=[];last=capital
    idx=sig.index.tolist();start=int(np.flatnonzero(sig.valid.to_numpy())[0])+1
    for i in range(start,len(idx)):
        dt=idx[i];target=bool(sig.state_target.iloc[i-1]);quote=p.loc[dt]
        if qty and dt in ac:
            div,split,pay=ac[dt]
            if div:due[pay]=due.get(pay,0)+qty*div
            if split!=1:qty=math.ceil(qty*split-1e-8)
        for pay in list(due):
            if pay<=dt:cash+=due.pop(pay)
        if quote.volume>0:
            if qty and not target:
                price=float(quote.open);n=qty;gross=price*n;fee=max(5,gross*.0003)+gross*impact
                cash+=gross-fee;qty=0;orders.append(dict(date=dt,signal_date=idx[i-1],side=-1,qty=n,price=price,fee=fee))
            elif target and qty==0:
                price=float(quote.open);n=int(cash/(price*100))*100
                while n>0 and n*price+max(5,n*price*.0003)+n*price*impact>cash:n-=100
                if n:
                    gross=price*n;fee=max(5,gross*.0003)+gross*impact;cash-=gross+fee;qty=n
                    orders.append(dict(date=dt,signal_date=idx[i-1],side=1,qty=n,price=price,fee=fee))
        nav=cash+sum(due.values())+qty*float(quote.close)
        assert cash>=-1e-6 and nav>0
        rows.append(dict(date=dt,qty=qty,cash=cash,nav=nav,ret=nav/last-1));last=nav
    return pd.DataFrame(rows),pd.DataFrame(orders)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--shock",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_standardized_shock_repair_20270102"/"strategy.py");a=p.parse_args()
 a.out.mkdir(exist_ok=True,parents=True);sh=module(a.shock);data,adj,actions,audit=prepare(a.root,a.source);audit.to_csv(a.out/"daily_source_audit.csv",index=False)
 # 2015-2019 disjoint stress, 2020 only source overlap validation.
 adj=adj.loc[adj.index<="2019-12-31",["510050","510300","510500"]];events=[];orders=[];daily=[]
 for po in ("immediate300","repair300"):
    s,e=sh.plan(adj,po,"all");e=e.reset_index(drop=True)
    for c in ("510300","510500","510210","159915"):
     for cap in (20000,30000,50000):
      for impact in (.0015,.003):
       r,o=sim(data,s,actions,c,cap,impact)
       key=dict(policy=po,code=c,capital=cap,impact=impact)
       for k,v in key.items():r[k]=v;o[k]=v
       daily.append(r);orders.append(o)
       for i,x in e.iterrows():
        nd=e.date.iloc[i+1] if i+1<len(e) else "9999-99-99"
        v=r[(r.date>x.date)&(r.date<=nd)]
        if len(v):events.append(dict(**key,date=x.date,trend=x.trend,entered=bool(x.entry_signal),ret=float(np.prod(1+v.ret)-1),flat=bool(v.qty.iloc[-1]==0)))
 P=pd.concat(daily);O=pd.concat(orders);E=pd.DataFrame(events);assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False)
 S=[]
 for (po,cap,impact),g in E[E.flat].groupby(["policy","capital","impact"]):
    v=g.pivot(index=["date","trend"],columns="code",values="ret").reset_index().dropna();q=v[[c for c in v.columns if c not in ("date","trend")]].mean(axis=1).to_numpy();up=v.trend.eq("uptrend").to_numpy();n=len(q)
    rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];x=q[ix];u=up[ix];valid=(u.sum(1)>0)&(u.sum(1)<n);x=x[valid];u=u[valid];b=(x*u).sum(1)/u.sum(1)-(x*~u).sum(1)/(~u).sum(1)
    S.append(dict(policy=po,capital=cap,impact=impact,dates=n,up=int(up.sum()),down=int((~up).sum()),up_mean=q[up].mean(),down_mean=q[~up].mean(),difference=q[up].mean()-q[~up].mean(),lo=np.quantile(b,.025),hi=np.quantile(b,.975),up_trim3=np.sort(q[up])[:-3].mean() if up.sum()>3 else np.nan))
 S=pd.DataFrame(S);S.to_csv(a.out/"date_summary.csv",index=False);print(audit.to_string(index=False));print(S[S.capital==50000].round(5).to_string(index=False));print("accounts",len(daily),"rows",len(P),"orders",len(O),"event intervals",len(E),"not flat",int((~E.flat).sum()),flush=True)
if __name__=="__main__":main()


