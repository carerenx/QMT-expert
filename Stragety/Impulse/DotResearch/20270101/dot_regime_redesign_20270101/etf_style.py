from pathlib import Path
import sys,json,math,statistics
from collections import Counter
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
OUT=ROOT/"dot_regime_redesign_20270101";D=ROOT/"v60/data"
sys.path.insert(0,str(ROOT/"lib"))
import pyarrow.parquet as pq
days=pd.DatetimeIndex(pd.read_csv(D/"calendar.csv",parse_dates=["date"]).date)
expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")
states=pd.read_csv(ROOT/"dot_regime_20270101/states.csv",parse_dates=["day"]).set_index("day")
a,b=days.get_loc(states.index[0]),days.get_loc(states.index[-1])
assert days[a:b+1].equals(states.index) and len(days)==1598
eligible=np.zeros(len(days),bool);eligible[a:b+1]=states.eligible.to_numpy(dtype=bool)
regime=np.full(len(days),"",dtype=object);regime[a:b+1]=states.regime.to_numpy()
assets=("159915","510050","510300","510500")
acts=pd.read_csv(D/"actions.tsv",sep="\t",dtype={"code":str})
acts.date=pd.to_datetime(acts.date);acts.payment=pd.to_datetime(acts.payment)
def roll(x,n,method="mean"):return getattr(pd.Series(x).rolling(n),method)().shift(1).to_numpy()
def ret(x,n):return pd.Series(x).pct_change(n).shift(1).to_numpy()
M={}
for c in assets:
    cols=["timestamp","open","high","low","close","volume","turnover"]
    t=pq.ParquetFile(D/(c+".pq")).read(columns=cols)
    assert pd.DatetimeIndex(t["timestamp"].to_numpy()).equals(expected)
    p=np.stack([t[k].to_numpy().reshape(-1,241) for k in cols[1:]],axis=-1)
    assert np.isfinite(p).all() and (p[:,:,:4]>0).all() and (p[:,:,4:]>=0).all()
    assert (p[:,:,1]>=np.maximum(p[:,:,0],p[:,:,3])).all() and (p[:,:,2]<=np.minimum(p[:,:,0],p[:,:,3])).all()
    close=p[:,-1,3];div=np.zeros(len(days));split=np.ones(len(days));pay={}
    for x in acts[acts.code==c].itertuples():
        i=days.get_loc(x.date);div[i]=x.cash;split[i]=x.split;pay[i]=days.get_loc(x.payment)
    ref=(np.r_[close[0],close[:-1]]-div)/split
    ratio=close/ref;adj=np.cumprod(ratio);scale=np.r_[adj[0],adj[:-1]]/ref
    hi=p[:,:,1].max(axis=1);lo=p[:,:,2].min(axis=1)
    tr=np.maximum(hi-lo,np.maximum(np.abs(hi-ref),np.abs(lo-ref)))/ref
    am=p[:,:31,4].sum(axis=1);ten=p[:,30,3]
    M[c]=dict(p=p,ref=ref,div=div,split=split,pay=pay,r20=ret(adj,20),r5=ret(adj,5),vol=roll(np.log(ratio),20,"std"),
        above=np.r_[np.nan,adj[:-1]]>roll(adj,20),change=ten/ref-1,openbounce=ten/p[:,0,0]-1,
        atr5=roll(tr,5),atr20=roll(tr,20),tenadj=ten*scale,ph=roll(hi*scale,20,"max"),morning=am,prioram=roll(am,20,"median"),
        adj1011=p[:,41,3]*scale)
assert np.allclose(M["510300"]["adj1011"][a:b+1],states.etf_adj_1011.to_numpy(),rtol=1e-10,atol=1e-10)
H={"up":5,"down":3,"range_high":3,"range_low":5,"dispersion":3}
def target(i,allowed):
    st=regime[i]
    if not eligible[i] or st not in H or (allowed!="combined" and allowed!=st):return None
    candidates=[]
    base=M["510300"]
    for c in assets:
        x=M[c];e20=x["r20"][i]-base["r20"][i];e5=x["r5"][i]-base["r5"][i]
        r20=x["r20"][i];r5=x["r5"][i];vol=x["vol"][i];change=x["change"][i]
        if not(np.isfinite(vol) and vol>0 and x["p"][i,30,4]>0):continue
        if st=="up":good=r20>0 and e20>0 and r5>0 and change>0;score=e20/vol
        elif st=="down":good=r20>0 and r5>0 and x["above"][i] and change>=0;score=-vol
        elif st=="range_high":good=r5<-.03 and x["openbounce"][i]>=.005;score=-r5/vol
        elif st=="range_low":
            good=x["atr20"][i]>0 and x["atr5"][i]<=.8*x["atr20"][i] and x["tenadj"][i]>x["ph"][i] and x["prioram"][i]>0 and x["morning"][i]>=1.3*x["prioram"][i]
            score=(x["tenadj"][i]/x["ph"][i]-1)/vol
        else:good=r20>0 and e5>.01 and change>0;score=e5
        if good and np.isfinite(score):candidates.append((score,c))
    if not candidates:return None
    return sorted(candidates,key=lambda x:(-x[0],x[1]))[0][1]
# All strategy selections are precomputed using only current and prior data.
targets={s:[target(i,s) for i in range(len(days))] for s in list(H)+["combined"]}
periods={"full":(a,b),"early":(a,days.searchsorted("2024-01-01")-1),"late":(days.searchsorted("2024-01-01"),b)}
summary=[];allorders=[];episodes=[];daily=[];actions_log=[]
def simulate(period,allowed,pressure,s,e):
    cash=50000.;holding=None;shares=0;due={};fees=0.;openround=None;rounds=[]
    expiry=None;exiting=False;trades=0;peak=cash;dd=0.;blocked=Counter();overlap=0;switches=0;last_code=None
    for i in range(s,e+1):
        day=str(days[i].date())
        if i in due:cash+=due.pop(i)
        if holding:
            x=M[holding]
            if x["div"][i]:
                value=shares*x["div"][i];pay=x["pay"][i];due[pay]=due.get(pay,0)+value;openround["div"]+=value
                actions_log.append(dict(period=period,allowed=allowed,pressure=pressure,day=day,code=holding,kind="div",shares=shares,amount=value,pay=str(days[pay].date())))
            if x["split"][i]!=1:
                old=shares;shares=int(math.floor(shares*x["split"][i]+1e-9))
                actions_log.append(dict(period=period,allowed=allowed,pressure=pressure,day=day,code=holding,kind="split",shares=shares,amount=shares-old,pay=day))
        if holding and (i>=expiry or not eligible[i]):exiting=True
        decision=targets[allowed][i] if not holding else holding if exiting else None
        side=-1 if holding and exiting else 1 if not holding and decision else 0
        value0=cash+sum(due.values())
        curve=np.full(241,value0,dtype=float)
        if holding:curve+=shares*M[holding]["p"][i,:,3]
        if side:
            x=M[decision];k=(41 if side>0 else 40)+(3 if pressure else 0)
            bar=x["p"][i,k];prev=x["p"][i,k-1];slip=.001 if pressure else .0005
            base=bar[3] if not pressure else bar[1] if side>0 else bar[2]
            price=math.ceil(base*(1+slip)*1000-1e-9)/1000 if side>0 else math.floor(base*(1-slip)*1000+1e-9)/1000
            limit=min(x["ref"][i]*1.095,prev[3]*1.01) if side>0 else max(x["ref"][i]*.905,prev[3]*.99)
            cap=math.floor(min(bar[4],prev[4])*.01)
            ok=(price<=limit if side>0 else price>=limit) and not(bar[1]==bar[2] and abs(bar[3]/x["ref"][i]-1)>=.045) and cap>0
            q=0
            if ok:
                if side>0:
                    q=min(cap//100*100,int(cash/price)//100*100)
                    while q and q*price+max(5,q*price*.0003)>cash+1e-8:q-=100
                else:
                    q=shares if cap>=shares else min(shares,cap//100*100)
            if q:
                assert q<=cap and (side<0 or q%100==0)
                fee=max(5,q*price*.0003);fees+=fee;trades+=1
                if side>0:
                    assert holding is None and eligible[i]
                    holding=decision;shares=q;cash-=q*price+fee;expiry=i+H[regime[i]]
                    openround=dict(period=period,allowed=allowed,pressure=pressure,code=holding,state=regime[i],start=day,buy=q*price,sell=0.,div=0.,fees=fee)
                    if last_code and holding!=last_code:switches+=1
                    last_code=holding
                else:
                    shares-=q;cash+=q*price-fee;openround["sell"]+=q*price;openround["fees"]+=fee
                    if shares==0:
                        openround["end"]=day
                        openround["net"]=openround["sell"]+openround["div"]-openround["buy"]-openround["fees"]
                        rounds.append(openround);openround=None;holding=None;exiting=False;expiry=None
                assert cash>=-1e-6 and shares>=0
                curve[k:]=cash+sum(due.values())+(shares*M[holding]["p"][i,k:,3] if holding else 0)
                allorders.append(dict(period=period,allowed=allowed,pressure=pressure,day=day,code=decision,side=side,minute=k,qty=q,price=price,fee=fee,limit=limit,cap=cap,cash=cash,shares=shares))
            else:blocked["buy" if side>0 else "sell"]+=1
        if holding and not eligible[i]:overlap+=1
        peaks=np.maximum.accumulate(np.r_[peak,curve])[1:];dd=min(dd,float(np.min(curve/peaks-1)));peak=float(peaks[-1])
        nav=float(curve[-1])
        assert abs(nav-(cash+sum(due.values())+(shares*M[holding]["p"][i,-1,3] if holding else 0)))<1e-6
        daily.append(dict(period=period,allowed=allowed,pressure=pressure,day=day,cash=cash,due=sum(due.values()),shares=shares,code=holding or "",nav=nav))
    realized=[r["net"] for r in rounds];episodes.extend(rounds)
    if not holding:assert abs(nav-50000-sum(realized))<1e-6
    return dict(period=period,allowed=allowed,pressure=pressure,rounds=len(rounds),wins=sum(x>0 for x in realized),trades=trades,final=nav,
        total=nav/50000-1,annualized=(nav/50000)**(365.25/max((days[e]-days[s]).days,1))-1,dd=dd,
        fees=fees,trim3=(nav-50000-sum(sorted(realized,reverse=True)[:3]))/50000,blocked=dict(blocked),
        held=holding or "",shares=shares,due=sum(due.values()),cash=cash,overlap_days=overlap,switches=switches,
        signals=sum(bool(v) for v in targets[allowed][s:e+1]))
for period,(s,e) in periods.items():
    for allowed in list(H)+["combined"]:
        for pressure in (False,True):
            r=simulate(period,allowed,pressure,s,e);summary.append(r)
            print(period,allowed,"pressure" if pressure else "normal",r["rounds"],round(r["total"]*100,3),round(r["dd"]*100,3),flush=True)
gate={}
for allowed in list(H)+["combined"]:
    required=[r for r in summary if r["allowed"]==allowed and r["period"] in ("early","late")]
    fails=[]
    for r in required:
        if not(r["rounds"]>=10 and r["total"]>0 and r["trim3"]>0 and r["dd"]>=-.25 and r["shares"]==0 and abs(r["due"])<1e-8):
            fails.append(r["period"]+"/"+("pressure" if r["pressure"] else "normal"))
    gate[allowed]=dict(pass_gate=not fails,failed=fails)
pd.DataFrame(summary).to_csv(OUT/"etf_style_summary.csv",index=False)
pd.DataFrame(allorders).to_csv(OUT/"etf_style_orders.csv",index=False)
pd.DataFrame(episodes).to_csv(OUT/"etf_style_rounds.csv",index=False)
pd.DataFrame(daily).to_csv(OUT/"etf_style_daily.csv",index=False)
pd.DataFrame(actions_log).to_csv(OUT/"etf_style_actions.csv",index=False)
(OUT/"etf_style_result.json").write_text(json.dumps(dict(summary=summary,gate=gate),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("GATE",json.dumps(gate))

