from pathlib import Path
import sys,json,statistics
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_regime_redesign_20270101"
ns={}
src=(OUT/"screen.py").read_text(encoding="utf-8").split("allrows=[];counts=[];ss=[]")[0]
exec(compile(src,"screen_readers","exec"),ns)
days=ns["days"]; eligible=ns["elig"];regime=ns["regime"];ETF=ns["ETF"];periods=ns["periods"]
cases={"up_reversal":("up","range_high"),"range_low_acceleration":("range_low","dispersion")}
pools=[("original",ROOT/"v64/data",105),("E",ROOT/"v73/E/data",134),("F",ROOT/"v73/F/data",123),
       ("C",ROOT/"v73/C/data",127),("D",ROOT/"v73/D/data",123)]
used=set();DATA={};CAND={};SCORE={};CODES={}
for pool,folder,n in pools:
    audit=pd.read_csv(folder/"audit.csv",dtype={"code":str})
    codes=sorted(c for c in audit.loc[audit.accepted,"code"] if c!="510300")
    assert len(codes)==n and not used.intersection(codes)
    used.update(codes);acts=ns["acts"](folder)
    d={c:ns["load"](c,folder,acts) for c in codes}
    def mat(k):return np.stack([d[c][k] for c in codes],axis=1)
    qual=mat("qual");r20=mat("r20");r5=mat("r5");r15=mat("r15old");vol=mat("vol")
    ch=mat("change");bounce=mat("openbounce")
    e20=r20-ETF["r20"][:,None];e5=r5-ETF["r5"][:,None];e15=r15-ETF["r15old"][:,None];em=ch-ETF["change"][:,None]
    valid=qual&(vol>0)&np.isfinite(e20)&np.isfinite(e5)&np.isfinite(e15)
    CAND[pool]={"up_reversal":valid&(r5<-.03)&(e5<-.02)&(bounce>=.005),
                "range_low_acceleration":valid&(e20>0)&(e5>.02)&(e5/5>e15/15)&(ch>0)&(em>0)}
    CODES[pool]=codes
    SCORE[pool]={"up_reversal":-e5/np.where(vol>0,vol,np.nan),
                 "range_low_acceleration":(e5-e15/3)/np.where(vol>0,vol,np.nan)}
    DATA[pool]=d
    print(pool,len(codes),"ready",flush=True)
rows=[];events=[];summary=[]
for case,(st,mech) in cases.items():
    common=np.logical_and.reduce([CAND[p][case].sum(axis=1)>=3 for p in ("original","E","F")])
    trigger=eligible&(regime==st)&common
    for period,(a,b) in periods.items():
        i=a
        while i<=b:
            if not trigger[i]:i+=1;continue
            if i+3>b:break
            j=i+3
            for k in range(i+1,j):
                if not eligible[k]: j=k;break
            event=dict(case=case,period=period,start=str(days[i].date()),end=str(days[j].date()),
                       original=int(CAND["original"][case][i].sum()),E=int(CAND["E"][case][i].sum()),F=int(CAND["F"][case][i].sum()))
            events.append(event)
            for pool,_,_ in pools:
                d=DATA[pool];codes=CODES[pool]
                ix=np.flatnonzero(CAND[pool][case][i]);names=[codes[k] for k in sorted(ix,key=lambda k:(-SCORE[pool][case][i,k],codes[k]))[:5]]
                if len(names)<3:
                    rows.append(dict(case=case,period=period,pool=pool,start=event["start"],end=event["end"],n=0,names="",gross=0.,net06=0.,pool_return=0.,etf=0.,capacity=0,corp=0,skipped=True));continue
                avnames=[c for c in codes if d[c]["qual"][i]]
                top,cap,corp=ns["group_value"](d,names,i,j,5)
                av,_,_=ns["group_value"](d,avnames,i,j,len(avnames));av*=len(names)/5
                etf=(ETF["sell_adj"][j]/ETF["buy_adj"][i]-1)*len(names)/5
                rows.append(dict(case=case,period=period,pool=pool,start=event["start"],end=event["end"],n=len(names),names=" ".join(names),gross=top,net06=top-.006*len(names)/5,pool_return=av,etf=float(etf),capacity=cap,corp=corp,skipped=False))
            i=j+1
        for pool,_,_ in pools:
            rr=[r for r in rows if r["case"]==case and r["period"]==period and r["pool"]==pool]
            s=dict(case=case,period=period,pool=pool,n=len(rr),skipped=sum(r["skipped"] for r in rr))
            if rr:
                delta=[r["gross"]-r["pool_return"] for r in rr]
                s.update(net06=statistics.mean(r["net06"] for r in rr),gross=statistics.mean(r["gross"] for r in rr),delta=statistics.mean(delta),
                         trim3=statistics.mean(sorted(delta)[:-3]) if len(delta)>3 else None,
                         capacity=sum(r["n"]>=3 and r["n"]==r["capacity"] for r in rr))
            summary.append(s)
gate={}
for case in cases:
    req=[r for r in summary if r["case"]==case and r["period"]!="full"]
    gate[case]=all(r["n"]>=10 and r["net06"]>0 and r["trim3"] is not None and r["trim3"]>0 for r in req)
pd.DataFrame(events).to_csv(OUT/"consensus_events.csv",index=False)
pd.DataFrame(rows).to_csv(OUT/"consensus_rounds.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"consensus_summary.csv",index=False)
(OUT/"consensus_result.json").write_text(json.dumps(dict(events=events,rows=rows,summary=summary,gate=gate),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("CONSENSUS",len(used),"stocks",len(events),"events",len(rows),"pool paths",gate)
for r in summary:print(r)

