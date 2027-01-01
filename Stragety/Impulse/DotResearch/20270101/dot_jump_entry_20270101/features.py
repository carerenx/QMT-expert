from pathlib import Path
import sys,math,hashlib,json
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_jump_entry_20270101"
# Use the same causal reader, add only already completed signal bar features.
p=(ROOT/"dot_dynamic_pool_20270101/screen.py").read_text(encoding="utf-8")
prefix=p.split("# broad 2020 profile")[0]
prefix=prefix.replace('keys=["adj"','keys=["ten_adj","change","openbounce","vol_morning","morning_prior","adj"')
exec(compile(prefix,"entry_features_reader","exec"))
OUT=ROOT/"dot_jump_entry_20270101"
P=pd.read_csv(ROOT/"dot_jump_decay_20270101/plans.csv",dtype={"picks":str})
P=P[P.variant=="top"].copy()
assert len(P)==49*9 and P.start.nunique()==49
lookup={(r.group,r.start):r for r in P.itertuples()}
states=ns["states"]; eadj=ETF["adj"];ma20=ns["roll"](eadj,20);ma60=ns["roll"](eadj,60)
out=[]
for g,codes in groups.items():
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    liq=mat("liq");prev=mat("prevraw");trade=mat("trade20");m120=mat("m120");m240=mat("m240");down=mat("downs");blocks=mat("blocks")
    qual=mat("qual");older=mat("scoreold");ten=mat("ten_adj");adj=mat("adj");change=mat("change")
    good=(liq>=1e8)&(prev>3)&(prev<90)&(trade>=18)&np.isfinite(m240)&np.isfinite(m120)&(down>0)&np.isfinite(blocks).all(axis=2)
    for day in sorted(P.start.unique()):
        rr=lookup[g,day];i=days.get_loc(day);m=days.get_loc(rr.formed)
        assert i>=m and m==days.searchsorted(str(days[i].to_period("M"))+"-01") 
        assert states.loc[day,"raw_jump"] and not states.loc[day,"raw_dip"]
        idx=np.flatnonzero(good[m]&qual[i]&np.isfinite(older[i]))
        order=sorted(idx,key=lambda j:(-older[i,j],codes[j]))
        assert rr.picks.split()==[codes[j] for j in order[:5]] and rr.eligible==len(order)
        et3=float(ETF["ten_adj"][i]/eadj[i-3]-1)
        morning=float(ETF["change"][i]);bounce=float(ETF["openbounce"][i])
        tr=float(eadj[i-1]/ma60[i]-1)
        breadth=float((ten[i,idx]/adj[i-3,idx]-1>0).mean())
        rel=change[i,order[:5]]-morning
        target_mean=float(rel.mean());target_count=int((rel>0).sum())
        vr=float(ETF["vol_morning"][i]/ETF["morning_prior"][i])
        # exact prior daily references: 3-day trigger includes entry date morning.
        assert et3>.025-1e-10 and abs(ETF["ten_adj"][i]/eadj[i-1]-1-morning)<1e-9
        prior=bool(states.iloc[states.index.get_loc(days[i])-1].raw_jump)
        rules=dict(trend=tr>0 and ma20[i]>ma60[i],morning=morning>0 and bounce>0,broad=breadth>=.60,target=target_count>=3 and target_mean>0,volume=vr>=1,fresh=not prior,moderate=et3<=.05,broad_morning=breadth>=.60 and morning>0 and bounce>0)
        out.append(dict(group=g,day=day,sample=rr.sample,formed=rr.formed,cutoff=day+" 10:00",eligible=len(order),picks=rr.picks,et3=et3,morning_ret=morning,openbounce=bounce,prior_trend=tr,breadth=breadth,target_count=target_count,target_mean=target_mean,volume_ratio=vr,logvol=float(np.log(vr)),prior_jump=prior,**rules))
    print("features",g,flush=True)
F=pd.DataFrame(out);assert len(F)==441 and F.groupby("group").size().eq(49).all()
# Independent raw benchmark + selected targets on three dates. Recompute features from exact source columns and known reference.
paths={c:ROOT/path for g,path,n in folders for c in groups[g]};paths["510300"]=ROOT/"v64/data"
samples=[sorted(F.day.unique())[0],sorted(F.day.unique())[24],sorted(F.day.unique())[-1]]
checked=0
for day in samples:
    i=days.get_loc(day);rr=F[(F.group=="original")&(F.day==day)].iloc[0];names=["510300"]+rr.picks.split();ret=[]
    for c in names:
        folder=paths[c];t=ns["pq"].ParquetFile(folder/(c+".pq")).read(columns=["open","close","volume"])
        op,p,v=[t[x].to_numpy().reshape(-1,241) for x in ("open","close","volume")]
        if c!="510300":op=op.round(2);p=p.round(2)
        a=ns["acts"](folder);div=0.;split=1.
        for x in a[(a.code==c)&(a.date==days[i])].itertuples():div=x.cash;split=x.split
        ref=(p[i-1,-1]-div)/split
        ret.append(float(p[i,30]/ref-1))
        if c=="510300":
            assert abs(ret[-1]-rr.morning_ret)<1e-12 and abs(p[i,30]/op[i,0]-1-rr.openbounce)<1e-12
            vr=float(v[i,:31].sum()/np.median(v[i-20:i,:31].sum(axis=1)))
            assert abs(vr-rr.volume_ratio)<1e-12
        else:assert abs(ret[-1]-D[c]["change"][i])<1e-12
        checked+=1
    rel=np.array(ret[1:])-ret[0]
    assert abs(rel.mean()-rr.target_mean)<1e-12 and sum(rel>0)==rr.target_count
F.to_csv(OUT/"features_frozen.csv",index=False)
feature_hash=hashlib.sha256((OUT/"features_frozen.csv").read_bytes()).hexdigest()
(OUT/"feature_audit.json").write_text(json.dumps(dict(count=len(F),raw_crosschecks=checked,sha256=feature_hash,cutoff="10:00 completed bar, prior features only"),indent=2))
print("frozen features",len(F),"checked",checked,feature_hash,flush=True)

