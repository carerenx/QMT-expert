from pathlib import Path
import sys,json,statistics,math
from collections import defaultdict
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_lowfreq_trend_20270101"
# Reuse the isolated audited price reader, extend only its output features.
base=(ROOT/"dot_regime_redesign_20270101/screen.py").read_text(encoding="utf-8").split("allrows=[];counts=[];ss=[]")[0]
base=base.replace('return dict(qual=qualification,scoreold=', 'return dict(adj=adj,prevadj=np.r_[adj[0],adj[:-1]],ma20=roll(adj,20),ma60=roll(adj,60),r60=lagret(adj,60),r55old=lagret(adj,55,6),r10=lagret(adj,10),vol60=roll(np.log(ratios),60,"std"),tenvol=v[:,30].copy(),qual=qualification,scoreold=')
ns={};exec(compile(base,"lowfreq_reader","exec"),ns)
days=ns["days"];a,b=ns["a"],ns["b"];cash=ns["elig"];periods=ns["periods"];ETF=ns["ETF"]
months=days.to_period("M");starts=np.flatnonzero(np.r_[True,months[1:]!=months[:-1]])
neighbor=pd.read_csv(ROOT/"dot_peer_timing_20270101/monthly_neighbors.csv",dtype={"code":str,"peers":str})
mappeer={(r.pool,r.month,r.code):r.peers.split() for r in neighbor.itertuples()}
pools=[("original",ROOT/"v64/data",105),("E",ROOT/"v73/E/data",134),("F",ROOT/"v73/F/data",123),("C",ROOT/"v73/C/data",127),("D",ROOT/"v73/D/data",123)]
used=set();rows=[];summaries=[];counts=[];incomplete=[]
variants=("trend","pullback","peer_confirm","periodic_rank")
Hs=(10,20)
for pool,folder,n in pools:
    aud=pd.read_csv(folder/"audit.csv",dtype={"code":str});codes=sorted(c for c in aud.loc[aud.accepted,"code"] if c!="510300")
    assert len(codes)==n and not used.intersection(codes)
    used.update(codes);acts=ns["acts"](folder);D={c:ns["load"](c,folder,acts) for c in codes}
    def mat(key):return np.stack([D[c][key] for c in codes],axis=1)
    qual=mat("qual");r60=mat("r60");r55=mat("r55old");r10=mat("r10");r20=mat("r20");vol=mat("vol60")
    prev=mat("prevadj");ma20=mat("ma20");ma60=mat("ma60");ten=mat("ten_adj");tenvol=mat("tenvol")
    score=(r55-ETF["r55old"][:,None])/np.where(vol>0,vol,np.nan)
    valid=qual&(vol>0)&np.isfinite(score)&np.isfinite(r60)&np.isfinite(r10)
    trend=valid&(r60>0)&(r60>ETF["r60"][:,None])&(prev>ma60)&(ma20>ma60)
    pull=trend&(r10<0)&(prev<ma20)&(ten>=ma20)
    confirmed=np.zeros(qual.shape,bool);cidx={c:i for i,c in enumerate(codes)}
    for z,start in enumerate(starts):
        end=starts[z+1] if z+1<len(starts) else len(days)
        if end<=a or start>b:continue
        m=str(months[start]);sl=slice(start,end)
        for j,c in enumerate(codes):
            group=mappeer.get((pool,m,c),[])
            if not group:continue
            assert 3<=len(group)<=5 and c not in group and all(x in cidx for x in group)
            inds=[cidx[x] for x in group]
            group60=r60[sl][:,inds].mean(axis=1)
            group20=(r20[sl][:,inds]>0).mean(axis=1)
            confirmed[sl,j]=(group60>0)&(group60>ETF["r60"][sl])&(group20>=.60)&(tenvol[sl][:,inds]>0).all(axis=1)
    masks={"trend":trend,"pullback":pull,"peer_confirm":trend&confirmed,"periodic_rank":valid}
    for scope in ("standalone","cash"):
        usable=np.ones(len(days),bool) if scope=="standalone" else cash
        for period,(s,e) in periods.items():
            for variant in variants:
                mask=masks[variant]
                counts.append(dict(pool=pool,scope=scope,period=period,variant=variant,eligible_days=int(usable[s:e+1].sum()),
                      qualified_days=int(((mask[s:e+1].sum(axis=1)>=3)&usable[s:e+1]).sum())))
                for H in Hs:
                    local=[];equity=1.;peak=1.;markdd=0.;util=0
                    i=s
                    while i<=e:
                        if not usable[i]:i+=1;continue
                        ix=np.flatnonzero(mask[i])
                        if len(ix)<3:i+=1;continue
                        if i+H>e:
                            incomplete.append(dict(pool=pool,scope=scope,period=period,variant=variant,H=H,day=str(days[i].date()),reason="boundary"))
                            break
                        j=i+H
                        if scope=="cash":
                            for k in range(i+1,j):
                                if not usable[k]:j=k;break
                        sel=sorted(ix,key=lambda k:(-score[i,k],codes[k]))[:5]
                        assert all(np.isfinite(score[i,k]) for k in sel)
                        names=[codes[k] for k in sel];nsel=len(names)
                        old_names=[codes[k] for k in sorted(np.flatnonzero(valid[i]),key=lambda k:(-score[i,k],codes[k]))[:nsel]]
                        allnames=[codes[k] for k in np.flatnonzero(valid[i])]
                        gross,cap,corp=ns["group_value"](D,names,i,j,5)
                        old,_,_=ns["group_value"](D,old_names,i,j,5)
                        av,_,_=ns["group_value"](D,allnames,i,j,len(allnames));av*=nsel/5
                        etf=float((ETF["sell_adj"][j]/ETF["buy_adj"][i]-1)*nsel/5)
                        net06=gross-.006*nsel/5;net03=gross-.003*nsel/5
                        # Diagnostic only: fixed notional slices, adjusted close marks during round.
                        # Apply estimated half friction at entry and full friction at exit.
                        # No order book/settlement/intraday claim.
                        initial=equity
                        path=sum(D[c]["adj"][i:j]/D[c]["buy_adj"][i] for c in names)/5+(5-nsel)/5
                        curve=initial*(path-.003*nsel/5)
                        allv=np.r_[peak,curve,initial*(1+net06)];pk=np.maximum.accumulate(allv)
                        markdd=min(markdd,float(np.min(allv/pk-1)));peak=float(pk[-1]);equity=initial*(1+net06)
                        util+=(j-i)*nsel/5
                        r=dict(pool=pool,scope=scope,period=period,variant=variant,H=H,start=str(days[i].date()),end=str(days[j].date()),length=j-i,
                               n=nsel,names=" ".join(names),old_names=" ".join(old_names),gross=gross,net06=net06,net03=net03,
                               old=old,pool_return=av,etf=etf,capacity=cap,corp=corp,compound=equity)
                        rows.append(r);local.append(r);i=j+1
                    z=dict(pool=pool,scope=scope,period=period,variant=variant,H=H,n=len(local),invested_fraction=util/(e-s+1),diagnostic_compound=equity-1,close_mark_dd=markdd)
                    if local:
                        avg=lambda k:statistics.mean(r[k] for r in local)
                        diff=[r["gross"]-r["pool_return"] for r in local]
                        z.update(gross=avg("gross"),net06=avg("net06"),net03=avg("net03"),delta_pool=statistics.mean(diff),
                                 delta_rank=statistics.mean(r["gross"]-r["old"] for r in local),etf=avg("etf"),old=avg("old"),pool_return=avg("pool_return"),
                                 trim3=statistics.mean(sorted(diff)[:-3]) if len(diff)>3 else None,
                                 avg_length=avg("length"),avg_seats=avg("n"),win=sum(r["net06"]>0 for r in local),
                                 capacity=sum(r["capacity"]==r["n"] for r in local),corp=sum(r["corp"]>0 for r in local))
                    summaries.append(z)
    print(pool,"done",flush=True)
lookup={(r["pool"],r["scope"],r["period"],r["variant"],r["H"]):r for r in summaries}
gate={}
for scope in ("standalone","cash"):
    for variant in variants[:3]:
        passed=[]
        for pool,_,_ in pools:
            q=[lookup[pool,scope,p,variant,20] for p in ("early","late")]
            if all(r["n"]>=10 and r["net06"]>0 and r["trim3"] is not None and r["trim3"]>0 for r in q):passed.append(pool)
        gate[scope+"/"+variant]=dict(pass_gate="original" in passed and len(passed)>=4,passed_pools=passed)
pd.DataFrame(rows).to_csv(OUT/"rounds.csv",index=False)
pd.DataFrame(summaries).to_csv(OUT/"summary.csv",index=False)
pd.DataFrame(counts).to_csv(OUT/"frequency.csv",index=False)
pd.DataFrame(incomplete).to_csv(OUT/"incomplete.csv",index=False)
(OUT/"result.json").write_text(json.dumps(dict(summary=summaries,gate=gate,paths=len(rows),incomplete=len(incomplete),stocks=len(used)),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("LOWFREQ",len(used),"stocks",len(rows),"paths",gate,flush=True)
for r in summaries:
    if r["period"]=="full" and r["H"]==20: print(r,flush=True)

