from pathlib import Path
import sys,json,statistics,math
from collections import Counter
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
OUT=ROOT/"dot_regime_redesign_20270101"
OLD=ROOT/"dot_regime_20270101"
sys.path.insert(0,str(ROOT/"lib"))
import pyarrow.parquet as pq
days=pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")
states=pd.read_csv(OLD/"states.csv",parse_dates=["day"]).set_index("day")
a,b=days.get_loc(states.index[0]),days.get_loc(states.index[-1])
assert len(days)==1598 and len(states)==1353
assert states.index.equals(days[a:b+1])
elig=np.zeros(len(days),bool);elig[a:b+1]=states.eligible.to_numpy(dtype=bool)
regime=np.full(len(days),"",dtype=object);regime[a:b+1]=states.regime.to_numpy()
assert int(elig.sum())==900
periods={"full":(a,b),"early":(a,days.searchsorted("2024-01-01")-1),"late":(days.searchsorted("2024-01-01"),b)}
H={"up":5,"down":3,"range_high":3,"range_low":5,"dispersion":3}
def lagret(adj,h,lag=1):
    return pd.Series(adj).pct_change(h).shift(lag).to_numpy()
def roll(x,h,what="mean"):
    r=pd.Series(x).rolling(h)
    return getattr(r,what)().shift(1).to_numpy()

def load(code,folder,actions):
    cols=["timestamp","open","high","low","close","volume","turnover"]
    t=pq.ParquetFile(folder/(code+".pq")).read(columns=cols)
    assert pd.DatetimeIndex(t["timestamp"].to_numpy()).equals(expected),code
    o,h,l,p,v,amt=[t[c].to_numpy().reshape(-1,241) for c in cols[1:]]
    assert all(np.isfinite(x).all() for x in (o,h,l,p,v,amt))
    assert (p>0).all() and (v>=0).all() and (amt>=0).all()
    assert (h>=np.maximum(o,p)).all() and (l<=np.minimum(o,p)).all()
    if code!="510300":o=o.round(2);h=h.round(2);l=l.round(2);p=p.round(2)
    close=p[:,-1];cash=np.zeros(len(days));split=np.ones(len(days))
    for x in actions[actions.code==code].itertuples():
        i=days.get_loc(x.date);cash[i]=x.cash;split[i]=x.split
    ref=(np.r_[close[0],close[:-1]]-cash)/split
    special={"000728":("2020-10-22",9.36),"600179":("2020-12-07",5.09)}
    if code in special:
        k,x=special[code];ref[days.get_loc(pd.Timestamp(k))]=x
    ratios=close/ref
    assert np.isfinite(ratios).all() and (ratios>0).all()
    adj=np.cumprod(ratios)
    scale=np.r_[adj[0],adj[:-1]]/ref
    dayhi=h.max(axis=1);daylo=l.min(axis=1)
    tr=np.maximum(dayhi-daylo,np.maximum(np.abs(dayhi-ref),np.abs(daylo-ref)))/ref
    adj_high=scale*dayhi
    liq=roll(amt.sum(axis=1),20,"median")
    ten=p[:,30];change=ten/ref-1
    qualification=(liq>=1e8)&(ten>3)&(ten<90)&(v[:,30]>0)&(np.abs(change)<.093)
    return dict(qual=qualification,scoreold=lagret(adj,10,11),r20=lagret(adj,20),r5=lagret(adj,5),r15old=lagret(adj,15,6),
     vol=roll(np.log(ratios),20,"std"),above_ma= np.r_[np.nan,adj[:-1]]>roll(adj,20),
     change=change,openbounce=ten/o[:,0]-1,atr5=roll(tr,5),atr20=roll(tr,20),
     ten_adj=scale*ten,priorhigh=roll(adj_high,20,"max"),vol_morning=v[:,:31].sum(axis=1),
     morning_prior=roll(v[:,:31].sum(axis=1),20,"median"),
     buy_raw=p[:,41].copy(),sell_raw=p[:,40].copy(),buy_adj=scale*p[:,41],sell_adj=scale*p[:,40],
     buy_cap=(np.minimum(v[:,40],v[:,41])*.01).astype(int),sell_cap=(np.minimum(v[:,39],v[:,40])*.01).astype(int),
     corporate=((cash!=0)|(split!=1)).cumsum())

def acts(folder):
    x=pd.read_csv(folder/"actions.csv",dtype={"code":str});x.date=pd.to_datetime(x.date);return x
ETF=load("510300",ROOT/"v64/data",acts(ROOT/"v64/data"))
assert np.allclose(ETF["buy_adj"][a:b+1],states.etf_adj_1011.to_numpy(),rtol=1e-10,atol=1e-10)

def group_value(D,names,i,j,nslots):
    assert names and nslots>=len(names) if D is not None else True
    ret=[];can=0;corp=0
    for c in names:
        x=D[c];ret.append(float(x["sell_adj"][j]/x["buy_adj"][i]-1))
        q=int(10000/x["buy_raw"][i])//100*100
        can+=int(q>=100 and x["buy_cap"][i]>=q and x["sell_cap"][j]>=q)
        corp+=int(x["corporate"][j]>x["corporate"][i])
    return sum(ret)/nslots,can,corp
allrows=[];counts=[];ss=[]
for pool,folder,n in [("original",ROOT/"v64/data",105),("E",ROOT/"v73/E/data",134),("F",ROOT/"v73/F/data",123)]:
    audit=pd.read_csv(folder/"audit.csv",dtype={"code":str})
    codes=sorted(c for c in audit.loc[audit.accepted,"code"] if c!="510300")
    assert len(codes)==n
    if pool=="original":orig=set(codes)
    elif pool=="E":assert not orig&set(codes);e_codes=set(codes)
    else:assert not (orig|e_codes)&set(codes)
    actions=acts(folder);D={}
    for m,c in enumerate(codes):
        D[c]=load(c,folder,actions)
        if (m+1)%50==0:print(pool,"verified",m+1,flush=True)
    # Eligibility and five independent, frozen conditions as daily x stock matrices.
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    qual=mat("qual");r20=mat("r20");r5=mat("r5");r15=mat("r15old");vol=mat("vol")
    above=mat("above_ma");change=mat("change");openbounce=mat("openbounce")
    e20=r20-ETF["r20"][:,None];e5=r5-ETF["r5"][:,None];e15=r15-ETF["r15old"][:,None]
    emorning=change-ETF["change"][:,None]
    valid=qual&(vol>0)&np.isfinite(e20)&np.isfinite(e5)&np.isfinite(e15)
    dispersion_score=(e5-e15/3)/np.where(vol>0,vol,np.nan)
    up_score=e20/np.where(vol>0,vol,np.nan)
    # Do not use cross-sectional information from ineligible or zero-volatility names.
    median_vol=np.full(len(days),np.nan)
    for i in range(len(days)):
        x=vol[i,valid[i]]
        if len(x):median_vol[i]=np.median(x)
    atr5=mat("atr5");atr20=mat("atr20");ten=mat("ten_adj");ph=mat("priorhigh")
    morning=mat("vol_morning");basev=mat("morning_prior")
    masks={
      "up":valid&(e20>0)&(r20>0)&above&(r5>=-.08)&(r5<0)&(change>0)&(openbounce>0),
      "down":valid&(e20>0)&(r20>0)&above&(vol<median_vol[:,None])&(change>0)&(emorning>0),
      "range_high":valid&(r5<-.03)&(e5<-.02)&(openbounce>=.005),
      "range_low":valid&(atr20>0)&(atr5<=.8*atr20)&(ten>ph)&(basev>0)&(morning>=1.3*basev),
      "dispersion":valid&(e20>0)&(e5>.02)&(e5/5>e15/15)&(change>0)&(emorning>0)}
    scores={"up":up_score,"down":up_score,"range_high":-e5/np.where(vol>0,vol,np.nan),
      "range_low":(ten/ph-1)/np.where(vol>0,vol,np.nan),"dispersion":dispersion_score}
    oldrank=mat("scoreold")
    for period,(s,e) in periods.items():
        for state in H:
            for mechanism,length in H.items():
                dates=[i for i in range(s,e+1) if elig[i] and regime[i]==state]
                num=np.array([int(masks[mechanism][i].sum()) for i in dates],dtype=int)
                counts.append(dict(pool=pool,period=period,state=state,mechanism=mechanism,state_days=len(dates),
                                   qualified_days=int((num>=3).sum()),none=int((num==0).sum()),median_candidates=float(np.median(num)) if len(num) else None))
                i=s
                while i<=e:
                    if not (elig[i] and regime[i]==state):i+=1;continue
                    ix=np.flatnonzero(masks[mechanism][i])
                    if len(ix)<3:i+=1;continue
                    if i+length>e:break
                    j=i+length
                    for k in range(i+1,j):
                        if not elig[k]:j=k;break
                    selected=sorted(ix,key=lambda k:(-scores[mechanism][i,k],codes[k]))[:5]
                    assert all(np.isfinite(scores[mechanism][i,k]) for k in selected)
                    names=[codes[k] for k in selected];nsel=len(names)
                    old_names=[codes[k] for k in sorted(np.flatnonzero(qual[i]),key=lambda k:(-oldrank[i,k],codes[k]))[:nsel]]
                    all_names=[codes[k] for k in np.flatnonzero(qual[i])]
                    assert len(all_names)>=len(names) and len(old_names)==nsel
                    top,cap,corp=group_value(D,names,i,j,5)
                    old_ret,_,_=group_value(D,old_names,i,j,5)
                    av,_,_=group_value(D,all_names,i,j,len(all_names));av*=nsel/5
                    etf=(ETF["sell_adj"][j]/ETF["buy_adj"][i]-1)*nsel/5
                    allrows.append(dict(pool=pool,period=period,state=state,mechanism=mechanism,start=str(days[i].date()),end=str(days[j].date()),
                      length=j-i,early_exit=bool(j<i+length),n=nsel,universe=len(all_names),names=" ".join(names),old_names=" ".join(old_names),
                      gross=top,old=old_ret,pool_return=av,etf=float(etf),net03=top-.003*nsel/5,net06=top-.006*nsel/5,capacity=cap,corp=corp))
                    i=j+1
    print("finished",pool,flush=True)

for pool in ("original","E","F"):
    for period in periods:
        for state in H:
            for mechanism in H:
                rr=[r for r in allrows if r["pool"]==pool and r["period"]==period and r["state"]==state and r["mechanism"]==mechanism]
                row=dict(pool=pool,period=period,state=state,mechanism=mechanism,rounds=len(rr))
                if rr:
                    avg=lambda k:float(np.mean([x[k] for x in rr]))
                    diffs=[r["gross"]-r["pool_return"] for r in rr]
                    row.update(gross=avg("gross"),net06=avg("net06"),pool_return=avg("pool_return"),
                        delta=statistics.mean(diffs),trim3=statistics.mean(sorted(diffs)[:-3]) if len(diffs)>3 else None,
                        capacity=sum(r["capacity"]==r["n"] for r in rr),avg_size=avg("n"))
                ss.append(row)
original=json.loads((OUT/"result.json").read_text(encoding="utf-8"))
for r in original["summary"]:
    x=next(v for v in ss if all(v[k]==r[k] for k in ("pool","period","state")) and v["mechanism"]==r["state"])
    assert x["rounds"]==r["rounds"]
    for k in ("gross","net06","delta","trim3"):
        if r.get(k) is None:assert x.get(k) is None
        else:assert abs(x[k]-r[k])<1e-12
passed=[]
for state in H:
    for mech in H:
        req=[r for r in ss if r["state"]==state and r["mechanism"]==mech and r["period"]!="full"]
        if all(r["rounds"]>=10 and r["net06"]>0 and r["trim3"] is not None and r["trim3"]>0 for r in req):
            passed.append((state,mech))
pd.DataFrame(allrows).to_csv(OUT/"mechanism_matrix_rounds.csv",index=False)
pd.DataFrame(ss).to_csv(OUT/"mechanism_matrix_summary.csv",index=False)
(OUT/"mechanism_matrix.json").write_text(json.dumps(dict(summary=ss,passed=passed,paths=len(allrows),diagonal_verified=len(original["summary"])),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("MATRIX",len(allrows),"paths; matched originally assigned mechanisms",len(original["summary"]),"summaries; gate pass:",passed)
for mech in H:
    for state in H:
        result=[r for r in ss if r["mechanism"]==mech and r["state"]==state and r["period"]=="full"]
        print(mech,state,[(r["pool"],r["rounds"],round(r.get("net06",0)*100,3) if r["rounds"] else None,round(r.get("trim3")*100,3) if r.get("trim3") is not None else None) for r in result])

