from pathlib import Path
import json,statistics
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_lowfreq_trend_20270101"
base=(OUT/"screen.py").read_text(encoding="utf-8").split("neighbor=pd.read_csv")[0]
ns={};exec(compile(base,"lowfreq_readers","exec"),ns)
days=ns["days"];ETF=ns["ETF"]
data=pd.read_csv(OUT/"adaptive_rounds.csv",dtype={"names":str})
summary=json.loads((OUT/"adaptive_result.json").read_text(encoding="utf-8"))["summary"]
lookup={(x["pool"],x["scope"],x["period"],x["variant"]):x for x in summary}
pools=[("original",ROOT/"v64/data"),("E",ROOT/"v73/E/data"),("F",ROOT/"v73/F/data"),("C",ROOT/"v73/C/data"),("D",ROOT/"v73/D/data")]
def metrics(seq):
    eq=1.;peak=1.;dd=0.
    for factors in seq:
        curve=np.r_[peak,eq*factors];peaks=np.maximum.accumulate(curve)
        dd=min(dd,float(np.min(curve/peaks-1)));peak=float(peaks[-1]);eq*=factors[-1]
    return float(eq-1),float(dd)
res=[];draws=[]
for pool,folder in pools:
    rr=data[(data.pool==pool)&(data.scope=="standalone")&data.variant.isin(["fixed20","market_gate"])]
    used=sorted(set(c for s in rr.names for c in s.split()))
    acts=ns["ns"]["acts"](folder);D={c:ns["ns"]["load"](c,folder,acts) for c in used}
    for pidx,period in enumerate(("full","early","late")):
        def paths(variant):
            rows=rr[(rr.period==period)&(rr.variant==variant)].sort_values("start")
            factors=[]
            for r in rows.itertuples():
                i=days.get_loc(pd.Timestamp(r.start));j=days.get_loc(pd.Timestamp(r.end));names=r.names.split()
                assert j-i==20 and len(names)==r.n
                curve=sum(D[c]["adj"][i:j]/D[c]["buy_adj"][i] for c in names)/5+(5-r.n)/5-.003*r.n/5
                factors.append(np.r_[curve,1+r.net06])
            return rows,factors
        fr,ff=paths("fixed20");gr,gf=paths("market_gate")
        fixed=lookup[pool,"standalone",period,"fixed20"];gate=lookup[pool,"standalone",period,"market_gate"]
        for f,x in ((ff,fixed),(gf,gate)):
            m=metrics(f);assert abs(m[0]-x["compound"])<1e-12 and abs(m[1]-x["close_mark_dd"])<1e-12
        w=gate["invested"]/fixed["invested"];assert 0<=w<=1.001 and len(gf)<=len(ff)
        scaled=metrics([1+w*(f-1) for f in ff])
        rng=np.random.default_rng(20270101+pidx)
        rands=[]
        for n in range(500):
            inds=np.sort(rng.choice(len(ff),len(gf),replace=False))
            ret,dd=metrics([ff[i] for i in inds]);rands.append((ret,dd))
            draws.append(dict(pool=pool,period=period,draw=n,compound=ret,dd=dd))
        vals=np.array(rands);ng=gate["compound"]
        etfs=[]
        for r in gr.itertuples():
            i=days.get_loc(pd.Timestamp(r.start));j=days.get_loc(pd.Timestamp(r.end));w2=r.n/5
            curve=1+w2*(ETF["adj"][i:j]/ETF["buy_adj"][i]-1-.0015)
            last=1+w2*(ETF["sell_adj"][j]/ETF["buy_adj"][i]-1-.003)
            etfs.append(np.r_[curve,last])
        et=metrics(etfs)
        res.append(dict(pool=pool,period=period,fixed_n=len(ff),gate_n=len(gf),scale=w,fixed=fixed["compound"],fixed_dd=fixed["close_mark_dd"],
            gate=ng,gate_dd=gate["close_mark_dd"],scaled=scaled[0],scaled_dd=scaled[1],
            random_p5=float(np.percentile(vals[:,0],5)),random_median=float(np.median(vals[:,0])),random_p95=float(np.percentile(vals[:,0],95)),
            random_dd_median=float(np.median(vals[:,1])),gate_beats=int(np.sum(ng>vals[:,0])),same_gate_etf=et[0],same_gate_etf_dd=et[1]))
    print(pool,"attribution done",flush=True)
pd.DataFrame(res).to_csv(OUT/"exposure_summary.csv",index=False)
pd.DataFrame(draws).to_csv(OUT/"exposure_random.csv",index=False)
(OUT/"exposure_result.json").write_text(json.dumps(dict(summary=res,draws=len(draws),reconstructed=30),indent=2,allow_nan=False),encoding="utf-8")
print("verified fixed/gate paths",30,"random",len(draws),flush=True)
for r in res:print(r)

