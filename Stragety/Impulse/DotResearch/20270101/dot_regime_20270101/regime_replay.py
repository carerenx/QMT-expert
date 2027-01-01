from pathlib import Path
import sys, json, math, statistics
from collections import Counter
import numpy as np
import pandas as pd

ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
OUT=ROOT/"dot_regime_20270101"
sys.path.insert(0,str(ROOT/"lib"))
D=ROOT/"v64/data"
days=pd.DatetimeIndex(pd.read_csv(D/"calendar.csv",parse_dates=["date"]).date)
assert len(days)==1598 and days.is_unique and days.is_monotonic_increasing
expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")
actions=pd.read_csv(D/"actions.csv",dtype={"code":str})
actions["date"]=pd.to_datetime(actions.date)
actions["payment"]=pd.to_datetime(actions.payment)
audit=pd.read_csv(D/"audit.csv",dtype={"code":str})
codes=sorted([p.stem for p in D.glob("*.pq") if p.stem!="510300"])
assert len(codes)==105 and set(codes+["510300"])==set(audit.loc[audit.accepted,"code"])
stock_ret={}
dividend=np.zeros(len(days));payment={}
def read_one(code,full=False):
    cols=["timestamp","close"] if not full else ["timestamp","open","high","low","close","volume","turnover"]
    import pyarrow.parquet as pq
    t=pq.ParquetFile(D/(code+".pq")).read(columns=cols)
    x=pd.DataFrame({c:t[c].to_numpy() for c in cols})
    assert pd.DatetimeIndex(x.timestamp).equals(expected),code
    if full:
        bars=x.iloc[:,1:].to_numpy(dtype=float).reshape(len(days),241,6)
        assert np.isfinite(bars).all() and (bars[:,:,4:]>=0).all()
        assert (bars[:,:,1]>=np.maximum(bars[:,:,0],bars[:,:,3])).all()
        assert (bars[:,:,2]<=np.minimum(bars[:,:,0],bars[:,:,3])).all()
        close=bars[:,-1,3]
    else:
        close=x.close.to_numpy(dtype=float).reshape(-1,241)[:,-1].round(2)
    assert np.isfinite(close).all() and (close>0).all()
    div=np.zeros(len(days));split=np.ones(len(days))
    for a in actions[actions.code==code].itertuples():
        j=days.get_loc(a.date); div[j]=a.cash;split[j]=a.split
        if full:
            assert a.split==1
            payment[j]=days.get_loc(a.payment)
            dividend[j]=a.cash
    ref=(np.r_[close[0],close[:-1]]-div)/split
    ratio=close/ref
    assert np.isfinite(ratio).all() and (np.abs(ratio-1)<.12).all(),code
    return ratio, (bars, ref) if full else None

rat,(bars,ref)=read_one("510300",True)
assert (bars[:,30,4]>0).all()
for j,c in enumerate(codes):
    stock_ret[c]=read_one(c)[0]
    if (j+1)%25==0: print("validated stocks",j+1,flush=True)
print("validated",len(codes)+1,"symbols",len(days),"full sessions",flush=True)
idx=pd.Series(rat,index=days).cumprod()
stock_idx=pd.DataFrame(stock_ret,index=days).cumprod()
prior=idx.shift(1); ma20=idx.rolling(20).mean().shift(1);ma60=idx.rolling(60).mean().shift(1)
up=(prior>ma20)&(ma20>ma60); down=(prior<ma20)&(ma20<ma60)
disp=stock_idx.pct_change(20).std(axis=1,ddof=1).shift(1)
disp_limit=disp.shift(1).rolling(120).median()
vol=pd.Series(np.log(rat),index=days).rolling(20).std().shift(1)
vol_limit=vol.shift(1).rolling(120).median()
assert (disp_limit.loc["2021-01-06":].notna()).all() and (vol_limit.loc["2021-01-06":].notna()).all()
move=pd.Series(bars[:,30,3]/ref,index=days)
dip=(pd.Series(rat,index=days).rolling(9).apply(np.prod,raw=True).shift(1)*move-1)<-.04
jump=(pd.Series(rat,index=days).rolling(2).apply(np.prod,raw=True).shift(1)*move-1)>.025
regime=np.select([dip,jump,up,down,disp>disp_limit,vol>vol_limit],
                 ["dip","jump","up","down","dispersion","range_high"],default="range_low")
# Reconstruct original target calendar, then validate vs V193. No future positions used.
baseline=pd.read_csv(ROOT/"v193/original/strict/daily.csv",parse_dates=["day"]).set_index("day")
start=days.get_loc(baseline.index[0]);end=days.get_loc(baseline.index[-1])
assert baseline.index.equals(days[start:end+1])
target=np.zeros(len(days),dtype=bool); remain=0
for i in range(start,end+1):  # V193 begins 2021-01-06 explicitly empty; do not inherit earlier signals
    if remain>0: target[i]=True;remain-=1
    elif dip.iloc[i]: target[i]=True;remain=11
    elif jump.iloc[i]: target[i]=True;remain=2
mismatch=np.flatnonzero(target[start:end+1] != (baseline.targets.to_numpy()>0))
assert len(mismatch)==0,[(str(days[start+j]),bool(target[start+j]),int(baseline.targets.iloc[j])) for j in mismatch[:15]]
# Both available capital and original target status are known at decision time.
# Require a fully settled prior close; do not use same-day end accounts.
prev_settled=(np.isclose(baseline.cash,baseline.nav,atol=1e-5,rtol=0)& (baseline.due==0)&(baseline.stranded==0))
eligible=np.zeros(len(days),dtype=bool)
eligible[start:end+1]=(~target[start:end+1]) & prev_settled.shift(1,fill_value=False).to_numpy()
adjusted_1011=np.r_[idx.iloc[0],idx.iloc[:-1].to_numpy()]*bars[:,41,3]/ref
R=["dip","jump","up","down","dispersion","range_high","range_low"]
periods={"full":(start,end),"early":(start,days.searchsorted("2024-01-01")-1),
         "late":(days.searchsorted("2024-01-01"),end)}
day_table=pd.DataFrame(dict(day=days,regime=regime,raw_dip=dip.to_numpy(),raw_jump=jump.to_numpy(),original_active=target,eligible=eligible,dispersion=disp,volatility=vol,etf_adj_1011=adjusted_1011))
rows=[]; episode_rows=[]
for period,(a,b) in periods.items():
    for mask_name,mask in [("all",np.ones(len(days),bool)),("cash",eligible)]:
        for state in R:
            use=(regime==state)&mask
            ns=int(use[a:b+1].sum())
            for h in (1,3,5):
                inds=np.flatnonzero(use[a:b-h+1])+a
                rets=adjusted_1011[inds+h]/adjusted_1011[inds]-1
                rows.append(dict(period=period,sample=mask_name,state=state,horizon=h,days=ns,n=len(inds),
                    mean=float(rets.mean()) if len(inds) else None,median=float(np.median(rets)) if len(inds) else None,
                    win=float((rets>0).mean()) if len(inds) else None))
            groups=[]
            for i in range(a,b):
                if use[i]:
                    if not groups or groups[-1][-1]!=i-1: groups.append([])
                    groups[-1].append(i)
            er=[adjusted_1011[g[-1]+1]/adjusted_1011[g[0]]-1 for g in groups]
            er_sort=sorted(er)
            episode_rows.append(dict(period=period,sample=mask_name,state=state,episodes=len(er),mean=float(np.mean(er)) if er else None,
             median=float(np.median(er)) if er else None,top3_removed_mean=float(np.mean(er_sort[:-3])) if len(er)>3 else None,
             best=max(er) if er else None,worst=min(er) if er else None))
print("calendar matched",len(baseline), "cash eligible",int(eligible.sum()),flush=True)

# One order per session; no extrapolation of minute capacity. Intraday mark uses the actual
# minute close; close-price fills with extra slip or pressured high/low fills plus slip.
# Cash is not re-used until proceeds are realized; provided fee/lot/timestamps frozen above.
def simulate(a,b,kind,pressure):
    cash=50000.;shares=0;due={};orders=[];nav=[];rounds=[];current=None;exit_pending=False
    skipped=Counter();first_fund=None;peak=50000.;maxdd=0.;totalfees=0.;sell_days=0
    def record_nav(v):
        nonlocal peak,maxdd
        peak=max(peak,v);maxdd=min(maxdd,v/peak-1)
    for i in range(a,b+1):
        if i in due:
            cash+=due.pop(i)
        if shares and dividend[i]:
            assert current is not None
            v=shares*dividend[i];due[payment[i]]=due.get(payment[i],0)+v
            current["div"]+=v
        desire=bool(eligible[i] and (kind=="cash_always" or regime[i]=="up"))
        if shares and not desire:exit_pending=True
        sell=shares>0 and exit_pending
        buy=desire and not exit_pending
        m=(40 if sell else 41)+(3 if pressure else 0) if (sell or buy) else -1
        done=False
        for k in range(241):
            if k==m:
                bar=bars[i,k];prevbar=bars[i,k-1];base=bar[2] if sell and pressure else bar[1] if buy and pressure else bar[3]
                side=-1 if sell else 1
                slip=.001 if pressure else .0005
                p=math.floor(base*(1-slip)*1000+1e-9)/1000 if sell else math.ceil(base*(1+slip)*1000-1e-9)/1000
                bound=max(ref[i]*.905,prevbar[3]*.99) if sell else min(ref[i]*1.095,prevbar[3]*1.01)
                cap=int(min(bar[4],prevbar[4])*.01)//100*100
                ok=(p>=bound if sell else p<=bound) and cap>=100 and not (bar[1]==bar[2] and abs(bar[3]/ref[i]-1)>=.045)
                q=0
                if ok:
                    if sell:q=min(shares,cap)
                    else:
                        q=min(cap,int(cash/p)//100*100)
                        while q and q*p+max(5,q*p*.0003)>cash+1e-9:q-=100
                if q:
                    fee=max(5,q*p*.0003);totalfees+=fee
                    if buy:
                        if current is None:current=dict(start=str(days[i].date()),buy=0.,sell=0.,div=0.,fees=0.);first_fund=first_fund or days[i]
                        current["buy"]+=q*p;shares+=q;cash-=q*p+fee
                    else:
                        current["sell"]+=q*p;shares-=q;cash+=q*p-fee;sell_days+=1
                    current["fees"]+=fee
                    orders.append(dict(day=str(days[i].date()),side=side,minute=k,price=p,qty=q,fee=fee,cash=cash,shares=shares,capacity=cap,limit=bound))
                    assert q%100==0 and q<=cap and cash>=-1e-7 and shares>=0
                    if not shares:
                        current["end"]=str(days[i].date())
                        current["pnl"]=current["sell"]-current["buy"]+current["div"]-current["fees"]
                        rounds.append(current);current=None;exit_pending=False
                elif sell or (buy and not shares): skipped["no_fill_sell" if sell else "no_fill_entry"]+=1
            record_nav(cash+shares*bars[i,k,3]+sum(due.values()))
        nav.append(cash+shares*bars[i,-1,3]+sum(due.values()))
    final=float(nav[-1]); ret=final/50000-1
    realized=[r["pnl"] for r in rounds]; best_three=sorted(realized,reverse=True)[:3]
    summary=dict(kind=kind,pressure=pressure,start=str(days[a].date()),end=str(days[b].date()),
      total_return=ret,annualized=(final/50000)**(365.25/max(1,(days[b]-days[a]).days))-1,
      maxdd=maxdd,fees=totalfees,trades=len(orders),rounds=len(rounds),
      win=sum(p>0 for p in realized),realized_net=sum(realized),
      net_remove_top3_realized=final-50000-sum(best_three),
      worst_round=min(realized) if realized else None,best_round=max(realized) if realized else None,
      cash=cash,due=sum(due.values()),shares=shares,final=final,skipped=dict(skipped))
    assert (not shares)==(current is None)
    if not shares:
        assert abs(final-50000-sum(realized))<1e-6
    return summary, orders, rounds, nav
summaries=[]; details={}; equity={}
for period,(a,b) in periods.items():
    for kind in ("trend_up","cash_always"):
        for pressure in (False,True):
            s,o,r,n=simulate(a,b,kind,pressure)
            s["period"]=period;summaries.append(s)
            key=f"{period}_{kind}_{'pressure' if pressure else 'normal'}"
            details[key]=(o,r);equity[key]=n
            print(key,round(s["total_return"]*100,3),round(s["maxdd"]*100,3),flush=True)
day_table.iloc[start:end+1].to_csv(OUT/"states.csv",index=False)
pd.DataFrame(rows).to_csv(OUT/"forward.csv",index=False)
pd.DataFrame(episode_rows).to_csv(OUT/"segments.csv",index=False)
for key,(o,r) in details.items():
    pd.DataFrame(o).to_csv(OUT/(key+"_orders.csv"),index=False)
    pd.DataFrame(r).to_csv(OUT/(key+"_rounds.csv"),index=False)
    pd.DataFrame({"nav":equity[key]}).to_csv(OUT/(key+"_nav.csv"),index=False)
result=dict(symbols=106,days=len(days),baseline_days=len(baseline),calendar_mismatch=len(mismatch),
            cash_eligible=int(eligible.sum()),data_last=str(days[end].date()),summaries=summaries,
            forward=rows,segments=episode_rows)
(OUT/"result.json").write_text(json.dumps(result,indent=2,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v)),encoding="utf-8")
print("DONE",OUT/"result.json",flush=True)

