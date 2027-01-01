from pathlib import Path
import sys,json,math
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
OUT=ROOT/"dot_regime_20270101";D=ROOT/"v64/data"
sys.path.insert(0,str(ROOT/"lib"))
import pyarrow.parquet as pq
days=pd.DatetimeIndex(pd.read_csv(D/"calendar.csv",parse_dates=["date"]).date)
expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")
actions=pd.read_csv(D/"actions.csv",dtype={"code":str})
actions.date=pd.to_datetime(actions.date)
codes=sorted(p.stem for p in D.glob("*.pq") if p.stem!="510300")
states=pd.read_csv(OUT/"states.csv",parse_dates=["day"]).set_index("day")
a=days.get_loc(states.index[0]);b=days.get_loc(states.index[-1])
elig=np.zeros(len(days),bool);elig[a:b+1]=states.eligible.to_numpy()
regime=np.full(len(days),"",dtype=object);regime[a:b+1]=states.regime.to_numpy()
assert len(codes)==105 and len(days)==1598
records={}
def load_stock(code):
    cols=["timestamp","close","volume","turnover"]
    t=pq.ParquetFile(D/(code+".pq")).read(columns=cols)
    assert pd.DatetimeIndex(t["timestamp"].to_numpy()).equals(expected)
    p=t["close"].to_numpy().reshape(-1,241);v=t["volume"].to_numpy().reshape(-1,241)
    amt=t["turnover"].to_numpy().reshape(-1,241)
    assert np.isfinite(p).all() and (p>0).all() and (v>=0).all() and (amt>=0).all()
    if code!="510300":p=p.round(2)
    close=p[:,-1];cash=np.zeros(len(days));split=np.ones(len(days))
    for x in actions[actions.code==code].itertuples():
        i=days.get_loc(x.date);cash[i]=x.cash;split[i]=x.split
    ref=(np.r_[close[0],close[:-1]]-cash)/split
    ratios=pd.Series(close/ref,index=days);adj=ratios.cumprod().to_numpy()
    scale=np.r_[adj[0],adj[:-1]]/ref
    liquid=pd.Series(amt.sum(axis=1),index=days).rolling(20).median().shift(1).to_numpy()
    ten=p[:,30]; eligible=(liquid>=1e8)&(ten>3)&(ten<90)&(v[:,30]>0)&(np.abs(ten/ref-1)<.093)
    score=ratios.rolling(10).apply(np.prod,raw=True).shift(11).to_numpy()
    return dict(eligible=eligible,score=score,buy_raw=p[:,41].copy(),sell_raw=p[:,40].copy(),
                buy_adj=scale*p[:,41],sell_adj=scale*p[:,40],
                buy_cap=(np.minimum(v[:,40],v[:,41])*.01).astype(int),
                sell_cap=(np.minimum(v[:,39],v[:,40])*.01).astype(int),
                corporate=((cash!=0)|(split!=1)).cumsum())
for j,c in enumerate(codes+["510300"]):
    records[c]=load_stock(c)
    if (j+1)%25==0:print("stock verified",j+1,flush=True)
assert len(records)==106
# ETF 10:11 valuation must agree with first-stage output exactly, up to float roundoff.
assert np.allclose(records["510300"]["buy_adj"][a:b+1],states.etf_adj_1011,rtol=1e-10,atol=1e-10)
def choices(i):
    eligible=[c for c in codes if records[c]["eligible"][i]]
    names=sorted(eligible,key=lambda c:(-records[c]["score"][i],c))
    assert len(names)>=10 and all(np.isfinite(records[c]["score"][i]) for c in names)
    return names
def valuation(c,i,j):
    d=records[c]
    value=float(d["sell_adj"][j]/d["buy_adj"][i]-1)
    q=int(10000/d["buy_raw"][i])//100*100
    feasible=q>=100 and d["buy_cap"][i]>=q and d["sell_cap"][j]>=q
    corp=bool(d["corporate"][j]>d["corporate"][i])
    return value,feasible,corp
def grouped(names,i,j):
    vals=[valuation(c,i,j) for c in names]
    return float(np.mean([v[0] for v in vals])),sum(v[1] for v in vals),sum(v[2] for v in vals)
periods={"full":(a,b),"early":(a,days.searchsorted("2024-01-01")-1),"late":(days.searchsorted("2024-01-01"),b)}
rows=[];skips=[]
for period,(s,e) in periods.items():
    for state in ("up","dispersion"):
        i=s
        while i<=e:
            if not elig[i] or regime[i]!=state:i+=1;continue
            if i+3>e:skips.append(dict(period=period,state=state,start=str(days[i].date()),reason="end_boundary"));break
            j=i+3
            # First day original cash eligibility is lost; no hindsight condition at entry.
            for k in range(i+1,j):
                if not elig[k]:j=k;break
            names=choices(i)
            top,ft,ct=grouped(names[:5],i,j)
            nxt,fn,cn=grouped(names[5:10],i,j)
            av,fa,ca=grouped(names,i,j)
            etf=valuation("510300",i,j)[0]
            rows.append(dict(period=period,state=state,start=str(days[i].date()),end=str(days[j].date()),days=j-i,
                       early_exit=j<i+3,pool=len(names),names=" ".join(names[:5]),next_names=" ".join(names[5:10]),
                       top=top,next=nxt,pool_return=av,etf=etf,top_feasible=ft,next_feasible=fn,pool_feasible=fa,
                       top_corp=ct,next_corp=cn,pool_corp=ca))
            i=j+1
summary=[]
for period in periods:
    for state in ("up","dispersion"):
        rr=[r for r in rows if r["period"]==period and r["state"]==state]
        for control in ("next","pool_return","etf"):
            delta=[r["top"]-r[control] for r in rr];rs=[r["top"] for r in rr]
            summary.append(dict(period=period,state=state,control=control,rounds=len(rr),top_mean=float(np.mean(rs)),
                comparator_mean=float(np.mean([r[control] for r in rr])),delta=float(np.mean(delta)),
                median_delta=float(np.median(delta)),strict_wins=sum(d>0 for d in delta),
                delta_without_top3=float(np.mean(sorted(delta)[:-3])) if len(delta)>3 else None,
                after_03=float(np.mean(rs))-.003,after_06=float(np.mean(rs))-.006,
                complete_top_capacity=sum(r["top_feasible"]==5 for r in rr),
                top_company_action_rounds=sum(r["top_corp"]>0 for r in rr),
                early_exits=sum(r["early_exit"] for r in rr)))
pd.DataFrame(rows).to_csv(OUT/"cross_section_rounds.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"cross_section_summary.csv",index=False)
pd.DataFrame(skips).to_csv(OUT/"cross_section_incomplete.csv",index=False)
(OUT/"cross_section.json").write_text(json.dumps(dict(rows=rows,summary=summary,skips=skips),indent=2,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v)),encoding="utf-8")
print("verified",len(rows),"paths; overlaps between full/early/late and states intentional",flush=True)
for x in summary:print(x,flush=True)

