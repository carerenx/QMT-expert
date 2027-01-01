from pathlib import Path
import sys,json,statistics,math
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_lowfreq_trend_20270101"
base=(OUT/"screen.py").read_text(encoding="utf-8").split("neighbor=pd.read_csv")[0]
ns={};exec(compile(base,"lowfreq_readers","exec"),ns)
days=ns["days"];a,b=ns["a"],ns["b"];periods=ns["periods"];cash=ns["cash"];ETF=ns["ETF"]
pools=[("original",ROOT/"v64/data",105),("E",ROOT/"v73/E/data",134),("F",ROOT/"v73/F/data",123),("C",ROOT/"v73/C/data",127),("D",ROOT/"v73/D/data",123)]
gate_market=ETF["prevadj"]>ETF["ma60"]
variants={"fixed20":(False,False),"market_gate":(True,False),"adaptive":(False,True),"gate_adaptive":(True,True)}
rows=[];summary=[]
for pool,folder,n in pools:
    aud=pd.read_csv(folder/"audit.csv",dtype={"code":str});codes=sorted(c for c in aud.loc[aud.accepted,"code"] if c!="510300")
    assert len(codes)==n
    acts=ns["ns"]["acts"](folder);D={c:ns["ns"]["load"](c,folder,acts) for c in codes}
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    qual=mat("qual");r60=mat("r60");r55=mat("r55old");vol=mat("vol60")
    prev=mat("prevadj");ma20=mat("ma20");ma60=mat("ma60")
    score=(r55-ETF["r55old"][:,None])/np.where(vol>0,vol,np.nan)
    valid=qual&(vol>0)&np.isfinite(score)&np.isfinite(r60)&np.isfinite(mat("r10"))
    trend=valid&(r60>0)&(r60>ETF["r60"][:,None])&(prev>ma60)&(ma20>ma60)
    for scope in ("standalone","cash"):
        usable=np.ones(len(days),bool) if scope=="standalone" else cash
        for period,(s,e) in periods.items():
            for variant,(gate,adaptive) in variants.items():
                equity=1.;peak=1.;dd=0.;exposure=0;rr=[]
                i=s
                while i+40<=e:
                    if not usable[i] or (gate and not gate_market[i]):i+=1;continue
                    ix=np.flatnonzero(trend[i])
                    if len(ix)<3:i+=1;continue
                    sel=sorted(ix,key=lambda k:(-score[i,k],codes[k]))[:5];names=[codes[k] for k in sel];nsel=len(names)
                    path=sum(D[c]["adj"][i:i+40]/D[c]["buy_adj"][i] for c in names)/5+(5-nsel)/5
                    cohort_peak=1.;peak_before=1.;hmax=40 if adaptive else 20;reason="max40" if adaptive else "fixed20";j=i+hmax;trigger_dd=None
                    for k in range(i+1,i+hmax+1):
                        mark=float(path[k-i-1]);cohort_peak=max(cohort_peak,mark);d=mark/cohort_peak-1.
                        if scope=="cash" and not usable[k]:j=k;reason="cash_lost";break
                        if adaptive:
                            if d<=-.10:
                                j=k;reason="trailing10";trigger_dd=d;break
                            if k-i>=10 and int((prev[k,sel]>ma20[k,sel]).sum())<=nsel/2:
                                j=k;reason="majority_trend";break
                    assert 1<=j-i<=hmax
                    gross,cap,corp=ns["ns"]["group_value"](D,names,i,j,5)
                    allnames=[codes[k] for k in np.flatnonzero(valid[i])]
                    av,_,_=ns["ns"]["group_value"](D,allnames,i,j,len(allnames));av*=nsel/5
                    net06=gross-.006*nsel/5
                    v=np.r_[peak,equity*(path[:j-i]-.003*nsel/5),equity*(1+net06)]
                    pk=np.maximum.accumulate(v);dd=min(dd,float((v/pk-1).min()));peak=float(pk[-1]);equity*=1+net06
                    row=dict(pool=pool,scope=scope,period=period,variant=variant,start=str(days[i].date()),end=str(days[j].date()),length=j-i,
                             n=nsel,names=" ".join(names),exit_reason=reason,trigger_dd=trigger_dd,
                             gross=gross,net06=net06,pool_return=av,capacity=cap,corp=corp,compound=equity)
                    rows.append(row);rr.append(row);exposure+=(j-i)*nsel/5;i=j+1
                x=dict(pool=pool,scope=scope,period=period,variant=variant,n=len(rr),compound=equity-1,close_mark_dd=dd,invested=exposure/(e-s+1))
                if rr:
                    de=[r["gross"]-r["pool_return"] for r in rr]
                    x.update(net06=statistics.mean(r["net06"] for r in rr),gross=statistics.mean(r["gross"] for r in rr),
                             delta=statistics.mean(de),trim3=statistics.mean(sorted(de)[:-3]) if len(de)>3 else None,
                             avg_hold=statistics.mean(r["length"] for r in rr),capacity=sum(r["n"]==r["capacity"] for r in rr),
                             trailing=sum(r["exit_reason"]=="trailing10" for r in rr),trend_exit=sum(r["exit_reason"]=="majority_trend" for r in rr),
                             cash_exit=sum(r["exit_reason"]=="cash_lost" for r in rr),max40=sum(r["exit_reason"]=="max40" for r in rr))
                summary.append(x)
    print(pool,"adaptive done",flush=True)
old=pd.read_csv(OUT/"rounds.csv",dtype={"names":str})
base=old[(old.variant=="trend")&(old.H==20)]
checked=0
for r in rows:
    if r["variant"]!="fixed20":continue
    matches=base[(base.pool==r["pool"])&(base.scope==r["scope"])&(base.period==r["period"])&(base.start==r["start"])]
    assert len(matches)==1
    x=matches.iloc[0];assert x.end==r["end"] and x.names==r["names"] and abs(x.net06-r["net06"])<1e-12
    checked+=1
gate={}
lookup={(r["pool"],r["scope"],r["period"],r["variant"]):r for r in summary}
for scope in ("standalone","cash"):
    for variant in variants:
        passed=[]
        for pool,_,_ in pools:
            pp=[lookup[pool,scope,q,variant] for q in ("early","late")]
            base=[lookup[pool,scope,q,"fixed20"] for q in ("early","late")]
            if all(r["n"]>=10 and r["net06"]>0 and r["trim3"] is not None and r["trim3"]>0 and r["close_mark_dd"]>=z["close_mark_dd"]-1e-12 for r,z in zip(pp,base)):passed.append(pool)
        gate[scope+"/"+variant]=dict(passed="original" in passed and len(passed)>=4,pools=passed)
pd.DataFrame(rows).to_csv(OUT/"adaptive_rounds.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"adaptive_summary.csv",index=False)
(OUT/"adaptive_result.json").write_text(json.dumps(dict(summary=summary,gate=gate,rows=len(rows),baseline_match=checked),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("ADAPTIVE",len(rows),"paths; baseline matches",checked,"gate",gate,flush=True)
for r in summary:
 if r["period"]=="full" and r["scope"]=="standalone":print(r)

