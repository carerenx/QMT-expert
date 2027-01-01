from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_jump_entry_20270101"
P=ROOT/"dot_jump_decay_20270101"
frozen=(OUT/"features_frozen.csv").read_bytes();audit=json.loads((OUT/"feature_audit.json").read_text());assert hashlib.sha256(frozen).hexdigest()==audit["sha256"]
F=pd.read_csv(OUT/"features_frozen.csv",dtype={"picks":str,"day":str})
R=pd.read_csv(P/"rounds.csv",dtype={"picks":str})
R=R[(R.variant=="top")&(R.hold==3)].copy()
Q=pd.read_csv(P/"invalid_quotes.csv");R["guarded"]=R.runid.isin(Q.runid)
assert len(R)==882 and R.settled.all()
Z=R.merge(F,left_on=["group","start","sample","picks","formed"],right_on=["group","day","sample","picks","formed"],validate="many_to_one")
assert len(Z)==882 and (Z.eligible_x==Z.eligible_y).all()
rules=["trend","morning","broad","target","volume","fresh","moderate","broad_morning"]
features=["et3","morning_ret","prior_trend","breadth","target_mean","logvol"]
# Walk-forward ridge training on prior MAIN strict, completed label times strictly earlier than target.
pred=[]
for g,z in Z[Z.pressure=="strict"].groupby("group"):
    z=z.sort_values("start")
    for r in z.itertuples():
        t=z[(z["sample"]=="main")&(z.end<r.start)&(z.start<r.start)&z.settled]
        assert (t.end<r.start).all() and (t.start<r.start).all()
        if len(t)<12:continue
        a=t[features].to_numpy();x=np.array([getattr(r,k) for k in features])
        means=a.mean(axis=0);sd=a.std(axis=0);sd=np.where(sd>1e-12,sd,1.)
        a=(a-means)/sd;x=(x-means)/sd;y=t.ret_mark.to_numpy();yy=y-y.mean()
        beta=np.linalg.solve(a.T@a+10*np.eye(len(features)),a.T@yy)
        forecast=float(y.mean()+x@beta)
        pred.append(dict(group=g,start=r.start,sample=r.sample,train_n=len(t),train_max_end=t.end.max(),train_first=t.start.min(),pred=forecast,ridge=forecast>0,coef=json.dumps(beta.tolist())))
PRED=pd.DataFrame(pred);PRED.to_csv(OUT/"ridge_predictions.csv",index=False)
assert (PRED.train_max_end<PRED.start).all()
# Each method receives exactly one row for each known opportunity; no capital reuse or accumulating fictitious exposure.
cases=[]
for r in Z.itertuples():
    for rule in rules:
        keep=bool(getattr(r,rule))
        cases.append(dict(group=r.group,start=r.start,sample=r.sample,pressure=r.pressure,rule=rule,keep=keep,base=r.ret_mark,net=r.ret_mark if keep else 0.,dd=r.dd if keep else 0.,base_dd=r.dd,guarded=r.guarded,settled=r.settled))
for r in Z.merge(PRED[["group","start","ridge","pred"]],on=["group","start"],validate="many_to_one").itertuples():
    keep=bool(r.ridge)
    cases.append(dict(group=r.group,start=r.start,sample=r.sample,pressure=r.pressure,rule="ridge",keep=keep,base=r.ret_mark,net=r.ret_mark if keep else 0.,dd=r.dd if keep else 0.,base_dd=r.dd,guarded=r.guarded,settled=r.settled))
C=pd.DataFrame(cases);C.to_csv(OUT/"opportunities.csv",index=False)
def parts(q):
    main=q[q["sample"]=="main"];supp=q[q["sample"]=="supplemental"]
    return [("main",main),("early",main[main.start<"2024-01-01"]),("late",main[main.start>="2024-01-01"]),("supplemental",supp)]
def compound_dd(ret):
    curve=np.r_[1.,np.cumprod(1+np.asarray(ret))]
    return float(curve[-1]-1),float((curve/np.maximum.accumulate(curve)-1).min())
stats=[];unguarded=[]
for (g,pressure,rule),z in C.groupby(["group","pressure","rule"]):
    for period,q in parts(z):
        q=q.sort_values("start")
        if not len(q):continue
        n=len(q);keep=q.keep.to_numpy(bool);r=q.base.to_numpy();kept=int(keep.sum());skip=n-kept
        actual=float(q.net.mean());base=float(r.mean());delta=q.net-q.base
        assert abs(actual-base-delta.mean())<1e-12
        expected=base*kept/n;seed=int.from_bytes(hashlib.sha256(f"20270101/{g}/{pressure}/{rule}/{period}".encode()).digest()[:8],"little")
        rng=np.random.default_rng(seed);ddraw=[]
        for _ in range(500):
            sel=rng.choice(n,kept,replace=False)
            ddraw.append(float(r[sel].sum()/n))
        draws=np.asarray(ddraw);pct=float((draws<actual-1e-12).mean()+.5*(abs(draws-actual)<=1e-12).mean())
        cc,cd=compound_dd(q.net);bc,bd=compound_dd(q.base)
        stats.append(dict(group=g,pressure=pressure,rule=rule,period=period,n=n,kept=kept,skip=skip,net=actual,base=base,delta=delta.mean(),trim3=float(np.sort(delta.to_numpy())[:-3].mean()) if n>3 else None,kept_mean=q.loc[keep,"base"].mean() if kept else None,skip_mean=q.loc[~keep,"base"].mean() if skip else None,kept_win=int((q.loc[keep,"net"]>0).sum()),timing=actual-expected,expected=expected,percentile=pct,compound=cc,base_compound=bc,compound_dd=cd,base_compound_dd=bd,ddworst=q.dd.min(),base_ddworst=q.base_dd.min(),settled=int(q.settled.all()),guarded=int(q.guarded.sum())))
        qq=q[~q.guarded&q.settled];d=qq.net-qq.base
        unguarded.append(dict(group=g,pressure=pressure,rule=rule,period=period,n=len(d),delta=d.mean(),trim3=np.sort(d.to_numpy())[:-3].mean() if len(d)>3 else None))
S=pd.DataFrame(stats);S.to_csv(OUT/"summary.csv",index=False);pd.DataFrame(unguarded).to_csv(OUT/"unguarded.csv",index=False)
G={}
for rule in rules+["ridge"]:
    passed=[];cells={}
    for g in Z.group.unique():
        q=S[(S.group==g)&(S.rule==rule)&S.period.isin(["early","late"])]
        ok=(q.kept>=(6 if rule=="ridge" else 8))&(q.skip>=3)&(q.net>0)&(q.delta>0)&(q.trim3>0)&(q.timing>0)&(q.percentile>=.75)&(q.settled==1)&(q.ddworst>=q.base_ddworst-1e-10)
        cells[g]=int(ok.sum())
        if len(q)==4 and ok.all():passed.append(g)
    G[rule]=dict(passed=passed,passing_cells=cells,pass_gate="original" in passed and "external" in passed and len(set(passed)&{"E","F","C","D","V84","peer72"})>=4)
# Same dates strict/half selection must match regardless modeled capacity.
for (g,rule,day),z in C.groupby(["group","rule","start"]):
    assert len(z)==2 and z.keep.nunique()==1
# Quantile-free rank correlation of continuous feature and actual event return; descriptive only.
ic=[]
for (g,pressure),z in Z.groupby(["group","pressure"]):
    for period,q in parts(z):
        for k in features+["openbounce"]:
            rho=q[k].rank().corr(q.ret_mark.rank())
            ic.append(dict(group=g,pressure=pressure,period=period,feature=k,n=len(q),spearman=rho))
pd.DataFrame(ic).to_csv(OUT/"feature_correlations.csv",index=False)
status=dict(features=len(F),raw_feature_checks=audit["raw_crosschecks"],feature_hash=audit["sha256"],outcomes=len(R),fixed_cases=int(C.rule.ne("ridge").sum()),ridge_cases=int(C.rule.eq("ridge").sum()),ridge_predictions=len(PRED),permutation_groups=len(S),permutations=len(S)*500,gates=G)
(OUT/"result.json").write_text(json.dumps(status,indent=2,default=lambda x:x.item()),encoding="utf-8")
print(json.dumps(status),flush=True)
print(S[(S.group.isin(["original","external"]))&(S.pressure=="strict")&(S.period.isin(["main","early","late"]))][["group","rule","period","n","kept","skip","net","base","delta","trim3","kept_mean","skip_mean","timing","percentile","compound_dd"]].to_string(index=False,float_format=lambda x:f"{x:.5f}"),flush=True)

